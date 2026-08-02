"""RAG over corpus/internal_ops/ and corpus/reference/ - Phase 4.

Chroma per docs/design/brief.md's stack decision ("either is fine, pick one and move
on"). Chunking is heading-aware rather than fixed-size: the internal SOPs
are short, hand-authored markdown with meaningful section numbers (e.g.
"2.1 Free float"), so splitting on headings gives citations a real locator
instead of an arbitrary character offset - directly serving the citation-
integrity requirement in 2-problem-framing.md.

Two corpora share this index: corpus/internal_ops/ (kind="sop" - the
firm's actual procedures) and corpus/reference/ (kind="glossary" - real,
cited FTSE methodology definitions, not firm policy). The kind travels
with every chunk so a caller can tell "this matched an internal SOP" from
"this matched a definition" - conflating the two would let a well-matched
glossary entry masquerade as evidence an internal SOP covers a change.

The index is built lazily on first use and persisted to .chroma/ (already
gitignored). Rebuilding is cheap - a handful of small files - so there's
no separate "reindex" step to remember; if either corpus changes, the
next run just re-embeds it (content-hashed ids make re-adding idempotent).
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from index_copilot.llm.client import LLMError, embed

logger = logging.getLogger("index_copilot.tools.vector_store")

ROOT = Path(__file__).resolve().parents[3]
SOP_DIR = ROOT / "corpus/internal_ops"
GLOSSARY_DIR = ROOT / "corpus/reference"
PERSIST_DIR = ROOT / ".chroma"
COLLECTION_NAME = "internal_ops"

# Meta-commentary sections that aren't actual glossary definitions and
# shouldn't be retrievable as if they were.
_EXCLUDED_LOCATORS = {"Validation note"}

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")

# A document heading like "SOP-001: Constituent Eligibility Screening" carries
# both an internal code and a human-readable title. An analyst reading a
# citation thinks in the title, not the code, so the label is shown
# title-first with the code kept in parentheses: "Constituent Eligibility
# Screening (SOP-001)". The code is retained (not dropped) so anything keyed
# on it still resolves - the eval scores SOP matches with `"SOP-001" in
# document`, and an audit trail wants the canonical id too. Headings with no
# code prefix (the index register, the glossary) are used verbatim.
_DOC_CODE_RE = re.compile(r"^([A-Z]{2,}-?\d+)\s*:\s*(.+)$")


def _readable_doc_label(heading_text: str, fallback: str) -> str:
    match = _DOC_CODE_RE.match(heading_text.strip())
    if match:
        code, title = match.group(1), match.group(2).strip()
        return f"{title} ({code})" if title else fallback
    return heading_text.strip() or fallback


@dataclass
class Chunk:
    document: str
    locator: str
    text: str
    kind: str  # "sop" | "glossary"


@dataclass
class RetrievedChunk:
    document: str
    locator: str
    text: str
    distance: float
    kind: str


def _chunk_markdown_file(path: Path, kind: str) -> list[Chunk]:
    lines = path.read_text().splitlines()
    doc_title = path.name
    section_heading = "intro"
    buffer: list[str] = []
    chunks: list[Chunk] = []

    def flush():
        text = "\n".join(buffer).strip()
        if text and section_heading not in _EXCLUDED_LOCATORS:
            chunks.append(Chunk(document=doc_title, locator=section_heading, text=text, kind=kind))
        buffer.clear()

    for line in lines:
        match = _HEADING_RE.match(line)
        if match:
            level, heading_text = len(match.group(1)), match.group(2).strip()
            if level == 1:
                # Doc title line - the analyst-facing document label, shown
                # title-first with the internal code in parentheses. Doesn't
                # start a new section for the title itself.
                doc_title = _readable_doc_label(heading_text, doc_title)
                continue
            flush()
            section_heading = heading_text
            continue
        buffer.append(line)
    flush()

    return chunks


def _load_all_chunks() -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(SOP_DIR.glob("*.md")):
        chunks.extend(_chunk_markdown_file(path, kind="sop"))
    for path in sorted(GLOSSARY_DIR.glob("*.md")):
        chunks.extend(_chunk_markdown_file(path, kind="glossary"))
    return chunks


def _chunk_id(chunk: Chunk) -> str:
    digest = hashlib.sha256(f"{chunk.document}|{chunk.locator}|{chunk.text}".encode()).hexdigest()
    return digest[:32]


def _get_collection():
    import chromadb

    client = chromadb.PersistentClient(path=str(PERSIST_DIR))
    return client.get_or_create_collection(COLLECTION_NAME)


def ensure_indexed() -> None:
    """Reconcile the collection against the current corpus on disk. Chunk
    ids are content hashes (document|locator|text), so an unchanged section
    keeps its id and is never re-embedded; only chunks that are new or
    whose text changed get embedded, and chunks for content that was
    edited away or deleted get pruned. This runs on every retrieve() call,
    not just when the collection is empty - a first version only indexed
    once and then silently kept serving stale content after any edit to
    corpus/internal_ops/, with nothing to invalidate it.

    Raises LLMError if embedding fails - an empty/partial index must not be
    mistaken for "no SOP matches", so building it is not allowed to fail
    silently."""
    collection = _get_collection()
    chunks = _load_all_chunks()
    if not chunks:
        logger.warning("No files found in %s or %s - nothing to index", SOP_DIR, GLOSSARY_DIR)
        return

    current_ids = {_chunk_id(c) for c in chunks}
    existing_ids = set(collection.get(include=[]).get("ids") or [])

    stale_ids = existing_ids - current_ids
    if stale_ids:
        collection.delete(ids=list(stale_ids))
        logger.info("vector_store_pruned count=%d", len(stale_ids))

    new_chunks = [c for c in chunks if _chunk_id(c) not in existing_ids]
    if not new_chunks:
        return

    vectors = embed([c.text for c in new_chunks])
    collection.add(
        ids=[_chunk_id(c) for c in new_chunks],
        embeddings=vectors,
        documents=[c.text for c in new_chunks],
        metadatas=[{"document": c.document, "locator": c.locator, "kind": c.kind} for c in new_chunks],
    )
    logger.info("vector_store_indexed count=%d dir=%s", len(new_chunks), PERSIST_DIR)


def _query_kind(collection, query_vector: list[float], kind: str, k: int) -> list[RetrievedChunk]:
    if k <= 0:
        return []
    result = collection.query(query_embeddings=[query_vector], n_results=k, where={"kind": kind})

    retrieved: list[RetrievedChunk] = []
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    for text, meta, distance in zip(documents, metadatas, distances):
        retrieved.append(
            RetrievedChunk(document=meta["document"], locator=meta["locator"], text=text, distance=distance, kind=kind)
        )
    return retrieved


def retrieve(query: str, k: int = 3, glossary_k: int = 1) -> list[RetrievedChunk]:
    """Two independent filtered searches over the same query embedding,
    not one shared top-k across both corpora. Tried the shared-top-k
    version first; the Phase 9 eval caught a real regression from it - a
    genuine but weak SOP match got crowded out of the top-3 once glossary
    content, which tends to score well on general FTSE terminology, was
    competing for the same slots. Filtering by `kind` means a glossary
    definition can never outrank (and therefore can never hide) a real SOP
    match, no matter how well-written the definition is.

    Raises LLMError on embedding failure - callers must treat that as a
    retrieval failure, not as "no SOP found"."""
    ensure_indexed()
    collection = _get_collection()
    if collection.count() == 0:
        return []

    query_vector = embed([query])[0]
    return _query_kind(collection, query_vector, "sop", k) + _query_kind(
        collection, query_vector, "glossary", glossary_k
    )
