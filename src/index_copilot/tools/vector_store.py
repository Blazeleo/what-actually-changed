"""RAG over corpus/internal_ops/ - Phase 4.

Chroma per BRIEF.md's stack decision ("either is fine, pick one and move
on"). Chunking is heading-aware rather than fixed-size: the internal SOPs
are short, hand-authored markdown with meaningful section numbers (e.g.
"2.1 Free float"), so splitting on headings gives citations a real locator
instead of an arbitrary character offset - directly serving the citation-
integrity requirement in docs/01-problem-framing.md.

The index is built lazily on first use and persisted to .chroma/ (already
gitignored). Rebuilding is cheap - five small files - so there's no
separate "reindex" step to remember; if the corpus changes, the next run
just re-embeds it (content-hashed ids make re-adding idempotent).
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from index_copilot.llm.client import LLMError, embed

logger = logging.getLogger("index_copilot.tools.vector_store")

CORPUS_DIR = Path(__file__).resolve().parents[3] / "corpus/internal_ops"
PERSIST_DIR = Path(__file__).resolve().parents[3] / ".chroma"
COLLECTION_NAME = "internal_ops"

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")


@dataclass
class Chunk:
    document: str
    locator: str
    text: str


@dataclass
class RetrievedChunk:
    document: str
    locator: str
    text: str
    distance: float


def _chunk_markdown_file(path: Path) -> list[Chunk]:
    lines = path.read_text().splitlines()
    doc_title = path.name
    section_heading = "intro"
    buffer: list[str] = []
    chunks: list[Chunk] = []

    def flush():
        text = "\n".join(buffer).strip()
        if text:
            chunks.append(Chunk(document=doc_title, locator=section_heading, text=text))
        buffer.clear()

    for line in lines:
        match = _HEADING_RE.match(line)
        if match:
            level, heading_text = len(match.group(1)), match.group(2).strip()
            if level == 1:
                # Doc title line - prefer it as the document label (more
                # readable than the raw filename) but don't start a new
                # section for it.
                doc_title = heading_text.split(":")[0].strip() or doc_title
                continue
            flush()
            section_heading = heading_text
            continue
        buffer.append(line)
    flush()

    return chunks


def _load_all_chunks() -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(CORPUS_DIR.glob("*.md")):
        chunks.extend(_chunk_markdown_file(path))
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
        logger.warning("No files found in %s - nothing to index", CORPUS_DIR)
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
        metadatas=[{"document": c.document, "locator": c.locator} for c in new_chunks],
    )
    logger.info("vector_store_indexed count=%d dir=%s", len(new_chunks), PERSIST_DIR)


def retrieve(query: str, k: int = 3) -> list[RetrievedChunk]:
    """Raises LLMError on embedding failure - callers must treat that as a
    retrieval failure, not as "no SOP found"."""
    ensure_indexed()
    collection = _get_collection()
    if collection.count() == 0:
        return []

    query_vector = embed([query])[0]
    result = collection.query(query_embeddings=[query_vector], n_results=min(k, collection.count()))

    retrieved: list[RetrievedChunk] = []
    ids = result.get("ids", [[]])[0]
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    for _id, text, meta, distance in zip(ids, documents, metadatas, distances):
        retrieved.append(
            RetrievedChunk(document=meta["document"], locator=meta["locator"], text=text, distance=distance)
        )
    return retrieved
