"""Watcher node: ingest a provider document, diff it against a prior
version, and interpret the result as a ranked, severity-classified list of
changes.

Diffing itself is deterministic text comparison, not an LLM asked to spot
changes - see docs/design/brief.md's Architecture section. Nothing in this module
estimates, infers or paraphrases what a rule now says; every string a
reviewer reads is text lifted verbatim out of one of the two documents.

Two layers, deliberately separate:

**Layer 1 - find the differing words.** Real ground rules PDFs re-print page
footers ("FTSE Russell", "16 of 36") and headers on every page; that
boilerplate is stripped before diffing. Diffing happens at the WORD level,
not the line level: PDF text extraction line-wraps according to each
version's own page layout, so a single sentence being shortened shifts every
subsequent line's wrap point for the rest of the paragraph, producing a giant
spurious line-diff block that buries the actual change. Word streams don't
have this problem - unrelated line-wrapping never touches word order, so a
genuine change (a threshold "25%" -> "10%") stays isolated to a short,
precisely-located span.

**Layer 2 - turn differing words into a change a human can act on.** This
layer exists because layer 1 alone produced output that was individually
correct and collectively unreadable, which a direct professional review of
the flagship diff caught: `difflib` opcodes have no concept of a sentence, no
idea that two opcodes are reporting one edit, and no way to tell rule text
from a page footnote. Concretely, layer 2:

- expands every differing span out to *sentence* boundaries in both versions,
  so a quote can never end mid-clause on a dangling "However, a" (it used to,
  because context was a fixed eight-word window);
- merges opcodes that land in the same sentence, so one edit is reported once;
- tags footnotes, appendices and front matter as publishing apparatus rather
  than letting an appendix footnote about "Midday indices" outrank an actual
  eligibility threshold, which the old "any short diff containing a digit
  wins" ranking did;
- grades each change material / clarifying / administrative against stated
  rules, and records which rule fired so the grade is auditable;
- groups changes that are the same underlying edit surfacing at several
  document locations, so the free-float change that touches four sections
  reads as one change in four places rather than four unrelated ones.

All of it is rule-based and testable. An LLM summarisation layer over these
opcodes was considered and not taken: it isn't needed for coherence, and
keeping the reviewer-facing text verbatim means the audit trail and the
readable view can never drift apart.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from index_copilot.graph.state import (
    DiffChange,
    DiffResult,
    DiffSegment,
    GraphState,
    SourceCitation,
)

# --------------------------------------------------------------- page furniture

# Universal forms, used as a floor for short documents where the repetition
# test below has too few pages to work with.
_BOILERPLATE_PATTERNS = [
    re.compile(r"^\d+\s+of\s+\d+$", re.IGNORECASE),
    re.compile(r"^page\s+\d+(\s+of\s+\d+)?$", re.IGNORECASE),
]

# Running headers/footers are found by repetition, not by matching a
# publisher's name.
#
# The previous approach was a list of literal FTSE patterns, which silently
# failed the moment the same publisher printed a slightly different footer:
# v15.2 sets its footer as "FTSE Russell  An LSEG Business  |  FTSE UK Index
# Series, v15.2, December 2021 12 of 36", nothing like v17.1's, so 36 pages of
# it flowed straight into the word stream and then into diff quotes, where it
# read as document content ("...December 2021 26 of 36 9.6 Suspension of
# Dealing..."). Detecting furniture by the property that actually defines it -
# the same line, modulo its page number, printed once per page - fixes that
# and is the only version of this that can work on a provider whose layout
# nobody wrote a regex for.
_FURNITURE_MIN_REPEATS = 4
_FURNITURE_MAX_CHARS = 160
_DIGIT_RUN = re.compile(r"\d+")


def _line_template(line: str) -> str:
    return _DIGIT_RUN.sub("#", " ".join(line.split()))


def _repeated_furniture(lines: list[str]) -> set[str]:
    """Line templates that repeat like page furniture. Length-capped so a
    genuinely repeated *rule* (long prose) is never mistaken for a footer,
    and digit-or-short gated because running headers always carry either a
    page/version number or are a bare publisher line."""
    counts = Counter(
        _line_template(line) for line in lines if len(line) <= _FURNITURE_MAX_CHARS
    )
    return {
        template
        for template, count in counts.items()
        if count >= _FURNITURE_MIN_REPEATS
        and ("#" in template or len(template) <= 40)
    }

# A page footnote: a marker digit, then the note. Recognised structurally
# rather than by content - footnotes sit at the bottom of a page, i.e.
# immediately before the running header/footer that ends it - so this holds
# for any publisher's PDF, not just this corpus.
_FOOTNOTE_RE = re.compile(r"^\d{1,2}\s+\S")

MAX_CITATIONS = 6
# Per-severity display quotas rather than one overall cap. A single cap taken
# off a severity-ranked list showed fourteen material changes and nothing else,
# which hides the shape of the diff: a reviewer signing this off should be able
# to see that the clarifying and administrative buckets exist, were graded, and
# are not where the substance is. Whatever is left over is counted in the
# summary, never silently dropped.
MAX_PER_SEVERITY = {"material": 8, "clarifying": 4, "administrative": 4}
# Display cap per side of a change. Past this a redline stops being read and
# starts being skipped; anything cut sets DiffChange.truncated so the reader
# is told, rather than left to read a fragment as if it were the whole rule.
_MAX_DISPLAY_WORDS = 70
_EQUAL_CONTEXT_WORDS = 12

_PERCENT_PATTERN = re.compile(r"\d+(?:\.\d+)?\s*%")
_MONEY_PATTERN = re.compile(r"[£$€]\s?\d[\d,.]*\s*(?:m|bn|million|billion)?", re.IGNORECASE)
_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)
_DATE_PATTERN = re.compile(
    rf"\b\d{{1,2}}\s+(?:{_MONTHS})\b|\b(?:{_MONTHS})\s+\d{{4}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b",
    re.IGNORECASE,
)
# A bare figure that is not a rule number, a version, or a footnote marker
# glued to the end of a word. Must *begin* a token - anchoring only on the
# right let "(ICB)6" (a footnote marker on a classification name) be read as
# the stated figure 6, and report a dividends section as a threshold change.
_COUNT_PATTERN = re.compile(r"(?:(?<=\s)|^)\d{1,4}(?:\.\d+)?(?![\w.%])")

# Ground rules documents number their own rules inline ("5.1.2", "6.4.A") -
# real structure already present in the text, just not attached to word
# index. A word-count offset ("near word 4388") means nothing to an analyst
# holding the actual PDF; a rule number is something they can Ctrl-F for.
_RULE_NUMBER_RE = re.compile(r"^\d{1,2}\.\d{1,2}(\.\d{1,2})?([A-Za-z])?$")
_RULE_SEARCH_WINDOW = 80


# ------------------------------------------------------------------- headings

# Ground rules documents print their own section titles as a short,
# standalone line ("6.4 Investability weightings", "5. Nationality") - a
# real, human-meaningful label an analyst would recognize from the actual
# PDF, not just a bare rule number. Distinguishing a heading from ordinary
# rule prose that happens to start with a number: a heading line is short
# and has no digits, periods, or parentheses in its title portion (rule
# prose is a full sentence and virtually always has one of those within a
# reasonable line length) - confirmed empirically clean (0 false positives
# observed) against the real ground rules corpus.
_HEADING_RE = re.compile(r"^(\d{1,2}(\.\d{1,2}){0,3}\.?)\s+([A-Z][a-zA-Z][a-zA-Z /&,-]{2,55})$")
_HEADING_MAX_LINE_CHARS = 70

# Appendices are headed by letter, not number, so the numbered-heading regex
# never matched them - which meant every appendix, footnote and status table
# in the back of the document inherited the last numbered heading in front of
# it. In the flagship pair that is 18% of the current document silently
# attributed to "12.1 Index methodology changes", including the appendix
# footnote that used to rank second in the citation list. Excluding a title
# containing "." rejects the contents-page form, which carries dot leaders
# and a page number ("Appendix C: ... Maintenance ......32"), and inline
# cross-references ("see Appendix B).").
_APPENDIX_RE = re.compile(r"^Appendix\s+([A-Z])(?:\s*[:–—-]?\s+([A-Z][^.]{2,58}))?$")


@dataclass
class DocumentMap:
    """One version of a document, flattened to the word stream the diff runs
    over, plus everything needed to say *where* a given word index sits:
    which section, which structural region, and whether it is a footnote.

    Positions are word indices into `words`, so they line up exactly with
    `SequenceMatcher` opcodes - the reason headings/regions are collected in
    the same pass that builds the word list rather than re-derived later.
    """

    words: list[str] = field(default_factory=list)
    headings: list[tuple[int, str]] = field(default_factory=list)
    regions: list[tuple[int, str]] = field(default_factory=list)
    footnotes: list[tuple[int, int]] = field(default_factory=list)
    heading_spans: set[tuple[int, int]] = field(default_factory=set)
    """Word spans occupied by the heading lines themselves - so a change that
    is *only* a heading being renumbered or recased can be told apart from a
    change to the rule underneath it."""

    breaks: set[int] = field(default_factory=set)
    """Word indices where a statement must end regardless of punctuation:
    both ends of every section heading. A heading carries no full stop, so
    without this it merges into the rule that follows it - and then a rule
    relocated to a different section reads as an edit to two headings rather
    than as the same rule appearing somewhere else."""


def _document_map(text: str) -> DocumentMap:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    furniture = _repeated_furniture(lines)

    doc = DocumentMap(regions=[(0, "front matter")])
    seen_body_heading = False
    in_appendices = False
    max_section = 0
    # Lines kept since the last piece of page furniture. A page's footnotes
    # are the trailing run of marker-led lines in this buffer.
    page: list[tuple[int, int, str]] = []

    def close_page() -> None:
        spans = _trailing_footnotes(page, max_section)
        doc.footnotes.extend(spans)
        # A line reclassified as a footnote is no longer a heading, and must
        # not go on labelling everything after it.
        for begin, finish in spans:
            doc.headings = [h for h in doc.headings if not begin <= h[0] < finish]
            doc.heading_spans.discard((begin, finish))
            doc.breaks -= {begin, finish}

    for stripped in lines:
        if _line_template(stripped) in furniture or any(
            pattern.match(stripped) for pattern in _BOILERPLATE_PATTERNS
        ):
            close_page()
            page = []
            continue

        start = len(doc.words)
        doc.words.extend(stripped.split())
        end = len(doc.words)
        page.append((start, end, stripped))

        if len(stripped) <= _HEADING_MAX_LINE_CHARS:
            heading = _HEADING_RE.match(stripped)
            if heading:
                label = f"{heading.group(1).rstrip('.')} {heading.group(3)}"
                doc.headings.append((start, label))
                doc.heading_spans.add((start, end))
                doc.breaks.update({start, end})
                max_section = max(max_section, _top_level_number(label))
                if not seen_body_heading:
                    seen_body_heading = True
                    doc.regions.append((start, "body"))
                continue
            appendix = _APPENDIX_RE.match(stripped)
            # Guarded on seen_body_heading so the contents page's own list of
            # appendices doesn't start the appendix region at word ~40.
            if appendix and seen_body_heading:
                title = (appendix.group(2) or "").strip()
                doc.headings.append(
                    (start, f"Appendix {appendix.group(1)}{f' {title}' if title else ''}")
                )
                doc.heading_spans.add((start, end))
                doc.breaks.update({start, end})
                if not in_appendices:
                    in_appendices = True
                    doc.regions.append((start, "appendix"))

    close_page()
    # "Front matter" only means anything relative to a body that was found.
    # A notice or press release with no numbered headings at all is all body -
    # without this, every change in one would be graded administrative for
    # sitting in front matter that does not exist.
    if not seen_body_heading:
        doc.regions = [(0, "body")]
    return doc


def _top_level_number(label: str) -> int:
    try:
        return int(label.split(" ", 1)[0].split(".")[0])
    except ValueError:
        return 0


def _trailing_footnotes(page: list[tuple[int, int, str]], max_section: int) -> list[tuple[int, int]]:
    """The footnote block at the bottom of a page: the trailing run of
    marker-led lines immediately before the page's header/footer. Stops at
    the first line that isn't one, so body prose above the block is never
    swept in.

    A footnote and a top-level section heading are the same shape - a number,
    a space, then text - so the two are told apart by the document's own
    numbering: a heading always advances past the last heading, while a
    footnote marker sitting alone at the foot of page 31 of a document that
    reached section 12 pages ago does not."""
    spans = []
    for start, end, line in reversed(page):
        if not _FOOTNOTE_RE.match(line):
            break
        heading = _HEADING_RE.match(line) if len(line) <= _HEADING_MAX_LINE_CHARS else None
        if heading:
            number = heading.group(1).rstrip(".")
            if "." in number or int(number) > max_section:
                break
        spans.append((start, end))
    return spans


def _normalize_words(text: str) -> list[str]:
    return _document_map(text).words


def _section_headings(text: str) -> list[tuple[int, str]]:
    return _document_map(text).headings


def _nearby_rule_number(words: list[str], index: int) -> str | None:
    """Search backward, then forward, from a diff's word index for the
    nearest rule-number-looking token already in the document text.
    Backward-first: a ground rules document states a rule's number before
    its text, so the governing rule is almost always just behind a change
    to it, not ahead. Returns None (never a fabricated guess) if nothing
    matches within the window - the caller falls back to plain language,
    not to the word-offset this replaces.

    Fallback only, used when `_section_at` finds no containing heading -
    a bare nearby number can accidentally match a cross-reference inside a
    sentence ("see rules 6.4 and 6.7") rather than the section actually
    governing the change, which `_section_at`'s heading-containment lookup
    doesn't have this failure mode for."""
    for start, stop, step in (
        (index - 1, max(index - _RULE_SEARCH_WINDOW, -1), -1),
        (index, min(index + _RULE_SEARCH_WINDOW, len(words)), 1),
    ):
        for i in range(start, stop, step):
            token = words[i].strip(".,;:()[]*•")
            if _RULE_NUMBER_RE.match(token):
                return token.rstrip(".")
    return None


def _rule_fallback(words: list[str], index: int) -> str | None:
    """`_nearby_rule_number`, worded to stand alone in a locator ("Rule
    5.1.2") since - unlike a real heading - a bare number has no title to
    carry the sentence on its own."""
    rule = _nearby_rule_number(words, index)
    return f"Rule {rule}" if rule else None


def _section_at(headings: list[tuple[int, str]], index: int) -> str | None:
    """The section containing word `index` - the last heading at or before
    it, not just whichever heading/number is textually nearest. None if
    `index` comes before any detected heading (e.g. document front-matter)."""
    result = None
    for start, label in headings:
        if start > index:
            break
        result = label
    return result


def _region_at(regions: list[tuple[int, str]], index: int) -> str:
    result = "body"
    for start, label in regions:
        if start > index:
            break
        result = label
    return result


def _canonical_number(label: str) -> str:
    """"5.0 Nationality" and "5 Nationality" are the same section printed by
    two versions of the same document; keyed on the number alone they unify."""
    number = label.split(" ", 1)[0]
    return re.sub(r"(\.0)+$", "", number.rstrip("."))


def _prefer_current_label(current_headings: list[tuple[int, str]], label: str | None) -> str | None:
    """Show the section the way the version the reader is holding prints it.
    Without this, a change located via the prior document reads as
    "5.0 Nationality" while its neighbour reads "5 Nationality", and a
    summary table lists one section twice under two names."""
    if not label:
        return label
    key = _canonical_number(label)
    for _start, current in current_headings:
        if _canonical_number(current) == key:
            return current
    return label


# ------------------------------------------------------------------ sentences

_SENTENCE_END_RE = re.compile(r"[.!?][\"'’)\]]?$")
_ABBREVIATIONS = {
    "no.", "nos.", "e.g.", "i.e.", "etc.", "vs.", "cf.", "ltd.", "plc.",
    "inc.", "co.", "corp.", "fig.", "approx.", "mr.", "ms.", "viz.", "al.",
}
# Cap on how far a span is expanded looking for a boundary. Lists and tables
# can run for hundreds of words without terminal punctuation; without a cap
# one bullet change would swallow a whole appendix table.
_MAX_SENTENCE_WORDS = 60


def _ends_sentence(word: str) -> bool:
    if not _SENTENCE_END_RE.search(word):
        return False
    # Strip opening punctuation before the abbreviation check: "(i.e." is the
    # same abbreviation as "i.e.", and missing that split every worked example
    # in the document at "(i.e." - leaving fragments like "capitalisation
    # (i.e." to be reported as whole rules that had been removed.
    if word.lstrip("([\"'“‘").lower() in _ABBREVIATIONS:
        return False
    core = word.rstrip(".!?\"'’)]")
    # A lone initial ("A.") ends nothing, and neither does a bare ordinal:
    # "12." opens a heading and "1." opens a numbered note, so treating them as
    # terminators split every such heading in two and hid heading-only edits
    # from the rule that grades them. Rule and version numbers ("5.1.2",
    # "v17.1") never reach here - they carry no trailing terminator - while
    # "25%5." (a footnote marker glued to a figure) does, and correctly ends
    # its sentence.
    return len(core) > 1 and not core.isdigit()


def _sentence_spans(words: list[str], breaks: set[int] | None = None) -> list[tuple[int, int]]:
    """Cut the word stream into statements: sentences, plus bullets, which a
    ground rules document uses as sentences with a marker instead of a full
    stop, plus section headings, which end whatever ran into them. Runs of
    text with no terminator at all (tables, index name lists) are hard-cut at
    `_MAX_SENTENCE_WORDS` so one unpunctuated table can never become a single
    enormous 'statement' - and, without the heading break, could swallow the
    start of the next section along with it."""
    breaks = breaks or set()
    spans: list[tuple[int, int]] = []
    start = 0
    for i, word in enumerate(words):
        end = None
        if i in breaks and i > start:
            end = i
        elif _ends_sentence(word):
            end = i + 1
        elif word == "•" and i > start:
            # The bullet opens the next statement rather than closing this one.
            end = i
        elif i - start >= _MAX_SENTENCE_WORDS:
            end = i + 1
        if end is not None and end > start:
            spans.append((start, end))
            start = end
    if start < len(words):
        spans.append((start, len(words)))
    return spans


# ---------------------------------------------------------------- diff blocks

_ALNUM_ONLY = re.compile(r"[^a-z0-9]+")


def _is_punctuation_only_change(core_before: str, core_after: str) -> bool:
    """True if the two spans are identical once punctuation/whitespace is
    stripped - e.g. "50%," vs "50%". These are PDF-reflow artifacts, not
    content changes, and being short they'd otherwise win the "smallest
    precise edit" ranking below by pure accident of size."""
    before_alnum = _ALNUM_ONLY.sub("", core_before.lower())
    after_alnum = _ALNUM_ONLY.sub("", core_after.lower())
    return before_alnum == after_alnum


@dataclass
class _Block:
    """One statement (or run of statements) that differs between versions.
    An empty prior span means the statement is new; an empty current span
    means it was removed."""

    p_start: int
    p_stop: int
    c_start: int
    c_stop: int


def _match_key(text: str) -> str:
    """What counts as 'the same statement' across two versions: the words,
    ignoring case and punctuation. PDF extraction drifts on both (a comma
    gained at a line wrap, a heading recased) and neither is a change anyone
    needs to review."""
    return " ".join(_ALNUM_ONLY.sub(" ", text.lower()).split())


# How similar two statements must be to count as the same statement rewritten
# rather than one removed and an unrelated one added. Calibrated on the real
# pair: "...a minimum free float of 10% if the issuing company is UK
# incorporated and a minimum free float of 25% if it is non-UK incorporated."
# against its replacement "...a minimum free float of 10%." sits at ~0.48, and
# genuinely unrelated ground-rules sentences sit well below 0.4 because the
# shared legal boilerplate is short relative to the whole statement.
_PAIR_RATIO = 0.45


def _pair(prior_keys: list[str], current_keys: list[str]) -> list[tuple[int | None, int | None]]:
    """Match up the statements inside one replaced region.

    `difflib` reports a replaced region as "these N statements became those M
    statements" and says nothing about which became which. Pairing them by
    similarity is what turns a rewritten rule into a redline instead of an
    unrelated deletion followed by an unrelated insertion - the failure mode
    where a relocated paragraph read as two disconnected changes."""
    taken: set[int] = set()
    pairs: list[tuple[int | None, int | None]] = []
    for i, prior_key in enumerate(prior_keys):
        best, best_ratio = None, _PAIR_RATIO
        for j, current_key in enumerate(current_keys):
            if j in taken:
                continue
            matcher = SequenceMatcher(None, prior_key, current_key)
            # quick_ratio is an upper bound - skipping on it avoids the real
            # comparison for the many obviously-unrelated pairs.
            if matcher.quick_ratio() < best_ratio:
                continue
            ratio = matcher.ratio()
            if ratio >= best_ratio:
                best, best_ratio = j, ratio
        if best is None:
            pairs.append((i, None))
        else:
            taken.add(best)
            pairs.append((i, best))
    pairs.extend((None, j) for j in range(len(current_keys)) if j not in taken)
    return pairs


def _blocks(prior: DocumentMap, current: DocumentMap) -> list[_Block]:
    """Align the two versions statement by statement.

    Word-level alignment (what this used to do) is right for *finding* that
    something changed and wrong for reporting it: its opcodes re-anchor on
    whatever words happen to survive an edit, so one rule rewrite comes back
    as several spans that each start and end mid-clause. Aligning whole
    statements and then redlining *inside* each one keeps the precision -
    every word shown is still verbatim from one of the two documents - while
    making every unit a reviewer sees a complete thing the document says.
    """
    prior_spans = _sentence_spans(prior.words, prior.breaks)
    current_spans = _sentence_spans(current.words, current.breaks)
    prior_keys = [_match_key(" ".join(prior.words[a:b])) for a, b in prior_spans]
    current_keys = [_match_key(" ".join(current.words[a:b])) for a, b in current_spans]

    blocks: list[_Block] = []
    matcher = SequenceMatcher(a=prior_keys, b=current_keys, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            blocks.append(
                _Block(prior_spans[i1][0], prior_spans[i2 - 1][1], _anchor(current_spans, j1), _anchor(current_spans, j1))
            )
            continue
        if tag == "insert":
            blocks.append(
                _Block(_anchor(prior_spans, i1), _anchor(prior_spans, i1), current_spans[j1][0], current_spans[j2 - 1][1])
            )
            continue

        # replace: pair the statements inside the region, then let the
        # leftovers on each side collapse into one removal and one addition.
        pairs = _pair(prior_keys[i1:i2], current_keys[j1:j2])
        unpaired_prior = [i1 + i for i, j in pairs if j is None]
        unpaired_current = [j1 + j for i, j in pairs if i is None]
        for i, j in pairs:
            if i is None or j is None:
                continue
            blocks.append(
                _Block(*prior_spans[i1 + i], *current_spans[j1 + j])
            )
        for group in _consecutive(unpaired_prior):
            blocks.append(
                _Block(prior_spans[group[0]][0], prior_spans[group[-1]][1], _anchor(current_spans, j1), _anchor(current_spans, j1))
            )
        for group in _consecutive(unpaired_current):
            blocks.append(
                _Block(_anchor(prior_spans, i1), _anchor(prior_spans, i1), current_spans[group[0]][0], current_spans[group[-1]][1])
            )

    return [
        block
        for block in sorted(blocks, key=lambda b: (b.c_start, b.p_start))
        if not _is_punctuation_only_change(
            " ".join(prior.words[block.p_start:block.p_stop]),
            " ".join(current.words[block.c_start:block.c_stop]),
        )
    ]


def _anchor(spans: list[tuple[int, int]], index: int) -> int:
    """Where a pure addition or removal sits in the *other* version - used to
    locate it in a document that doesn't contain it."""
    if not spans:
        return 0
    return spans[min(index, len(spans) - 1)][0]


def _consecutive(indexes: list[int]) -> list[list[int]]:
    """Contiguous statements added or removed together are one edit, not one
    edit per sentence."""
    groups: list[list[int]] = []
    for index in indexes:
        if groups and index == groups[-1][-1] + 1:
            groups[-1].append(index)
        else:
            groups.append([index])
    return groups


def _segments(before: list[str], after: list[str]) -> tuple[list[DiffSegment], bool]:
    """Word-level redline over two snapped statements, with unchanged runs in
    the middle elided down to context. Returns the segments and whether
    anything was shortened."""
    truncated = False
    matcher = SequenceMatcher(a=before, b=after, autojunk=False)
    opcodes = [op for op in matcher.get_opcodes()]
    changed_positions = [n for n, op in enumerate(opcodes) if op[0] != "equal"]
    first_change = changed_positions[0] if changed_positions else 0
    last_change = changed_positions[-1] if changed_positions else len(opcodes) - 1

    segments: list[DiffSegment] = []

    def emit(op: str, words: list[str], keep: str = "all") -> None:
        nonlocal truncated
        if not words:
            return
        if keep == "tail" and len(words) > _EQUAL_CONTEXT_WORDS:
            words = ["…", *words[-_EQUAL_CONTEXT_WORDS:]]
            truncated = True
        elif keep == "head" and len(words) > _EQUAL_CONTEXT_WORDS:
            words = [*words[:_EQUAL_CONTEXT_WORDS], "…"]
            truncated = True
        elif keep == "both" and len(words) > 2 * _EQUAL_CONTEXT_WORDS:
            words = [*words[:_EQUAL_CONTEXT_WORDS], "…", *words[-_EQUAL_CONTEXT_WORDS:]]
            truncated = True
        elif len(words) > _MAX_DISPLAY_WORDS:
            words = [*words[:_MAX_DISPLAY_WORDS], "…"]
            truncated = True
        segments.append(DiffSegment(op=op, text=" ".join(words)))

    for n, (tag, i1, i2, j1, j2) in enumerate(opcodes):
        if tag == "equal":
            run = before[i1:i2]
            if n < first_change:
                emit("equal", run, keep="tail")
            elif n > last_change:
                emit("equal", run, keep="head")
            else:
                emit("equal", run, keep="both")
            continue
        emit("delete", before[i1:i2])
        emit("insert", after[j1:j2])

    return segments, truncated


# ------------------------------------------------------------- classification

# Words that carry an obligation. Generic regulatory modality rather than
# index-specific vocabulary, so the same grading works on an MSCI or S&P
# notice - the point is whether what someone *has to do* changed, not
# whether a particular provider's phrasing appears.
_OBLIGATION_WORDS = {
    "must", "shall", "will", "required", "require", "requires", "requirement",
    "requirements", "minimum", "maximum", "least", "eligible", "eligibility",
    "ineligible", "excluded", "exclude", "mandatory", "prohibited", "may",
    "should", "not", "only", "unless", "except",
    # Words that open or close a condition. Without these, rule 5.1.2 losing
    # "...UK nationality provided: • sole listing • minimum free float of 10%"
    # in favour of a flat "...UK nationality." graded as clarifying: no figure
    # moved inside that sentence and no modal verb changed, yet two conditions
    # on UK nationality had just disappeared.
    "provided", "providing", "subject", "condition", "conditions", "criteria",
    "criterion", "threshold", "thresholds", "qualify", "qualifies",
    "restricted", "restriction", "restrictions",
}

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "at", "by",
    "with", "is", "are", "was", "were", "be", "been", "it", "its", "this",
    "that", "these", "those", "as", "if", "from", "will", "which", "has",
    "have", "had", "not", "any", "all", "than", "then", "there", "their",
    "such", "may", "must", "shall", "into", "under", "within", "where",
    "when", "each", "other", "also",
}


def _tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[^A-Za-z0-9%£$€.-]+", text.lower()) if w]


def _content_tokens(text: str) -> list[str]:
    out = []
    for token in _tokens(text):
        stripped = token.strip(".,;:()[]*•-")
        # Numbers are handled by _figures; treating "1.4" as a content word
        # made a pure renumbering look like a wording change.
        if len(stripped) < 3 or stripped in _STOPWORDS or not re.search(r"[a-z]", stripped):
            continue
        out.append(stripped)
    return out


def _stems(tokens: list[str]) -> set[str]:
    """Crude singularisation, enough to stop "securities"/"security" and
    "indices"/"index" counting as different subjects when comparing two
    changes. Not used for the phrases shown to a reader - those keep the
    document's own wording."""
    return {t[:-1] if len(t) > 4 and t.endswith("s") else t for t in tokens}


# A rule number is not a figure. "1.4 IOSCO" becoming "1.3 IOSCO" is the
# document being renumbered, and reading it as "the threshold moved from 1.4
# to 1.3" is exactly the kind of confident nonsense this layer exists to stop.
_RULE_REFERENCE = re.compile(
    r"\b(?:rule|rules|section|sections|appendix|paragraph|clause|table|figure|note)\s+"
    r"\d+[\w.]*|\b\d{1,2}(?:\.\d{1,3}){1,3}[A-Za-z]?\b",
    re.IGNORECASE,
)


def _figures(text: str) -> list[str]:
    """Stated figures inside a span: percentages, amounts, dates, then bare
    counts. Ordered most-specific-first so "10%" is reported as a percentage
    rather than also showing up as the count "10"."""
    found: list[str] = []
    remaining = _RULE_REFERENCE.sub(" ", text)
    for pattern in (_PERCENT_PATTERN, _MONEY_PATTERN, _DATE_PATTERN):
        for match in pattern.findall(remaining):
            value = match if isinstance(match, str) else match[0]
            if value.strip():
                found.append(re.sub(r"\s+", "", value.strip()))
        remaining = pattern.sub(" ", remaining)
    found.extend(_COUNT_PATTERN.findall(remaining))
    # Dedupe, preserving order - "10% ... 10%" is one stated figure.
    seen: set[str] = set()
    return [f for f in found if not (f in seen or seen.add(f))]


_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def _has_words(text: str) -> bool:
    """Whether a span contains prose at all. Distinguishes a renumbering
    ("1.4" -> "1.3") from a stopword-level rewording ("which" -> "that"):
    the first is administrative, the second is a real if minor edit to the
    document's wording and belongs in the clarifying bucket, not hidden."""
    return bool(_WORD_RE.search(text))


def _obligation_counts(text: str) -> Counter:
    return Counter(t for t in _tokens(text) if t.strip(".,;:") in _OBLIGATION_WORDS)


def _changed_text(segments: list[DiffSegment], op: str) -> str:
    return " ".join(s["text"] for s in segments if s["op"] == op)


def _classify(
    region: str,
    segments: list[DiffSegment],
    relocated: bool = False,
    heading_only: bool = False,
) -> tuple[str, str, str, list[str], list[str]]:
    """Grade one change. Returns (kind, severity, reason, figures_before,
    figures_after).

    Deliberately a short, stated rule set rather than a score: a reviewer who
    disagrees with a grading can point at the rule that produced it, and the
    grading can be regression-tested. Rules are checked in order; the first
    one that fires wins."""
    removed = _changed_text(segments, "delete")
    added = _changed_text(segments, "insert")
    none: list[str] = []

    if relocated:
        return (
            "relocation",
            "administrative",
            "the same statement appears in both versions, in a different place",
            none,
            none,
        )

    if region != "body":
        where = {
            "footnote": "a page footnote",
            "appendix": "an appendix",
            "front matter": "the contents/front matter",
        }[region]
        return "apparatus", "administrative", f"sits in {where}, not in the rule text", none, none

    figures_before, figures_after = _figures(removed), _figures(added)

    # A section title being renumbered or recased ("12.0 Announcing Changes" ->
    # "12. Announcing changes") is housekeeping on the document, not a change
    # to what it requires. Graded here rather than left in the clarifying
    # bucket, where four consecutive rows of it crowded out real rewordings.
    if heading_only and not (figures_before and figures_after):
        return (
            "apparatus",
            "administrative",
            "a section heading was renumbered or recased",
            none,
            none,
        )

    # A figure on both sides of the same edit is the strongest signal there
    # is: the document stated a number here, and now states a different one.
    if figures_before and figures_after and figures_before != figures_after:
        return (
            "threshold",
            "material",
            f"a stated figure changed: {' / '.join(figures_before)} → {' / '.join(figures_after)}",
            figures_before,
            figures_after,
        )

    # Nothing but numbering or punctuation moved. Checked after the figure
    # test above, not before it: "25%." -> "10%." also contains no words, and
    # grading the flagship threshold change as formatting would be the worst
    # miss this function could make.
    if not _has_words(removed) and not _has_words(added) and figures_before == figures_after:
        return (
            "apparatus",
            "administrative",
            "numbering or formatting only, no wording change",
            none,
            none,
        )

    # A whole statement appearing or disappearing. Checked before the
    # obligation and figure tests below because for a wholesale removal those
    # produce a true-but-useless reading - a deleted sentence that happened to
    # contain "12 decimal places" is not "the figure 12 changed to nothing",
    # it is a rule that no longer exists.
    if not removed.strip():
        return (
            "requirement_added",
            "material",
            "a new statement was added to the rule text",
            none,
            figures_after,
        )
    if not added.strip():
        return (
            "requirement_removed",
            "material",
            "an existing statement was removed from the rule text",
            figures_before,
            none,
        )

    before_obligations = _obligation_counts(removed)
    after_obligations = _obligation_counts(added)
    gained = sorted(set((after_obligations - before_obligations).elements()))
    lost = sorted(set((before_obligations - after_obligations).elements()))
    if gained or lost:
        if gained and not lost:
            kind, detail = "requirement_added", f"an obligation was added ({', '.join(gained)})"
        elif lost and not gained:
            kind, detail = (
                "requirement_removed",
                f"an obligation was removed ({', '.join(lost)})",
            )
        else:
            kind, detail = (
                "rewording",
                f"the obligation wording was rewritten ({', '.join(lost)} → {', '.join(gained)})",
            )
        return kind, "material", detail, figures_before, figures_after

    if figures_before != figures_after:
        detail = (
            f"a stated figure was removed here ({' / '.join(figures_before)})"
            if figures_before
            else f"a stated figure was introduced here ({' / '.join(figures_after)})"
        )
        return "threshold", "material", detail, figures_before, figures_after

    return (
        "rewording",
        "clarifying",
        "wording changed; no stated figure or obligation was altered",
        none,
        none,
    )


# --------------------------------------------------------------------- themes

# Two changes are the same underlying edit surfacing in two places when they
# talk about the same thing in the same words. Measured on the full snapped
# statements (not the differing words alone) because the subject of a change
# usually sits in the unchanged part of the sentence: the flagship edit's
# differing words are "the above parameters" -> "10%", and the phrase that
# identifies what it is about - "free float" - is in the surrounding clause.
# A theme links material changes that touch the *same stated figure* in
# different sections - the reviewer-facing answer to "is this the same rule
# change I already read about, or a second one?".
#
# An earlier version clustered on lexical similarity instead and had to be
# thrown away: over a document whose every paragraph is written in the same
# legal register, token overlap linked genuinely unrelated edits and produced
# themes like "market capitalisation" spanning eleven changes with nothing in
# common. A shared percentage is narrow, checkable, and wrong far less often -
# on the flagship pair it links exactly the two places 25% disappeared from.
#
# Only percentages and amounts. Bare counts are excluded because in an index
# document "100" and "250" are index names rather than thresholds, and years
# are excluded because every document is full of them - "2016" briefly linked
# four unrelated edits that happened to cite the same regulation's date.
_THEME_FIGURE_RE = re.compile(r"%|[£$€]")
_THEME_MAX_MEMBERS = 6


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    return set(zip(tokens, tokens[1:]))


def _original_phrase(text: str, phrase: tuple[str, str]) -> str:
    """The document's own casing for a theme phrase - "free float", not a
    stemmed "Free Floa"."""
    match = re.search(rf"\b{re.escape(phrase[0])}\W+{re.escape(phrase[1])}\b", text, re.IGNORECASE)
    return match.group(0) if match else " ".join(phrase)


def _cluster(changes: list[DiffChange]) -> None:
    """Assign theme ids in place. Only material changes are considered - a
    figure recurring through the document's boilerplate is not a finding."""
    candidates = [n for n, c in enumerate(changes) if c["severity"] == "material"]
    figures = {
        n: {
            f
            for f in changes[n]["values_before"] + changes[n]["values_after"]
            if _THEME_FIGURE_RE.search(f)
        }
        for n in candidates
    }

    by_figure: dict[str, list[int]] = {}
    for n in candidates:
        for figure in figures[n]:
            by_figure.setdefault(figure, []).append(n)

    theme_id = 0
    assigned: set[int] = set()
    for figure, members in sorted(by_figure.items(), key=lambda kv: -len(kv[1])):
        members = [n for n in members if n not in assigned]
        # One section restating a figure is not a theme; a figure appearing in
        # most changes is the document's subject, not a change to it.
        if len(members) < 2 or len(members) > _THEME_MAX_MEMBERS:
            continue
        if len({changes[n]["section"] for n in members}) < 2:
            continue
        theme_id += 1
        # Name the theme after what the figure is *about*, using the phrase
        # most of its members share. Requiring a phrase common to *all* of
        # them yielded nothing on the real case (five changes about free float,
        # no single two-word phrase in every one) and left the theme labelled
        # with a bare "10%", which tells a reader nothing.
        phrases: Counter = Counter()
        for n in members:
            phrases.update(
                _bigrams(_content_tokens(f"{changes[n]['before']} {changes[n]['after']}"))
            )
        common = [p for p, count in phrases.most_common() if count * 2 >= len(members)]
        label = (
            f"{_original_phrase(' '.join(changes[n]['before'] or changes[n]['after'] for n in members), common[0])} ({figure})"
            if common
            else figure
        )
        for n in members:
            assigned.add(n)
            changes[n]["theme_id"] = theme_id
            changes[n]["theme"] = label


# ------------------------------------------------------------------- assembly

_SEVERITY_RANK = {"material": 0, "clarifying": 1, "administrative": 2}
# What a reviewer wants to see first, in order: a threshold that moved, then a
# requirement that disappeared, then one that appeared, then wording, then
# relocations and page furniture.
_KIND_RANK = {
    "threshold": 0,
    "requirement_removed": 1,
    "requirement_added": 2,
    "rewording": 3,
    "relocation": 4,
    "apparatus": 5,
}


def _in_footnote(footnotes: list[tuple[int, int]], start: int, stop: int) -> bool:
    return any(start < end and stop > begin for begin, end in footnotes)


# A statement that disappears from one place and reappears near-verbatim in
# another is a relocation, not a removal plus an unrelated addition - the
# failure mode where a reviewer was shown a rule being deleted and, rows
# later, an unrelated-looking rule being added, with nothing connecting them.
_RELOCATION_RATIO = 0.9


def _mark_relocations(prior: DocumentMap, current: DocumentMap, blocks: list[_Block]) -> set[int]:
    """Indices of blocks that are one half of a relocation, and the id of the
    block each was matched to. Both halves are kept (an analyst should be able
    to see where text went) but graded administrative, since the document says
    the same thing either way."""
    removed = [n for n, b in enumerate(blocks) if b.p_stop > b.p_start and b.c_stop == b.c_start]
    added = [n for n, b in enumerate(blocks) if b.c_stop > b.c_start and b.p_stop == b.p_start]
    keys = {
        n: _match_key(" ".join(prior.words[blocks[n].p_start:blocks[n].p_stop]))
        for n in removed
    }
    keys.update(
        {n: _match_key(" ".join(current.words[blocks[n].c_start:blocks[n].c_stop])) for n in added}
    )

    relocated: set[int] = set()
    taken: set[int] = set()
    for r in removed:
        for a in added:
            if a in taken or not keys[r] or not keys[a]:
                continue
            if SequenceMatcher(None, keys[r], keys[a]).ratio() >= _RELOCATION_RATIO:
                relocated.update({r, a})
                taken.add(a)
                break
    return relocated


def _build_changes(prior: DocumentMap, current: DocumentMap) -> list[DiffChange]:
    changes: list[DiffChange] = []
    blocks = _blocks(prior, current)
    relocated = _mark_relocations(prior, current, blocks)

    for index, block in enumerate(blocks):
        before_words = prior.words[block.p_start:block.p_stop]
        after_words = current.words[block.c_start:block.c_stop]
        segments, truncated = _segments(before_words, after_words)
        if not any(s["op"] != "equal" for s in segments):
            continue

        # Which version decides where a change "is": the current one, except
        # for a pure removal, which by definition only exists in the prior.
        # Text moved out of a footnote into the rules is a real body change,
        # and this ordering gets that right.
        if after_words:
            region = _region_at(current.regions, block.c_start)
            if _in_footnote(current.footnotes, block.c_start, block.c_stop):
                region = "footnote"
        else:
            region = _region_at(prior.regions, block.p_start)
            if _in_footnote(prior.footnotes, block.p_start, block.p_stop):
                region = "footnote"

        # Locate a change where its text actually lives. For a pure removal
        # that is the prior version - the current document has no such rule to
        # point at - relabelled to the current version's own heading text so a
        # summary never lists "5.0 Nationality" and "5 Nationality" as two
        # different sections.
        from_current = _section_at(current.headings, block.c_start)
        from_prior = _prefer_current_label(
            current.headings, _section_at(prior.headings, block.p_start)
        )
        candidates = [from_current, from_prior] if after_words else [from_prior, from_current]
        candidates += [
            _rule_fallback(current.words, block.c_start),
            _rule_fallback(prior.words, block.p_start),
        ]
        section = next((c for c in candidates if c), None)

        heading_only = (block.c_start, block.c_stop) in current.heading_spans or (
            (block.p_start, block.p_stop) in prior.heading_spans and not after_words
        )
        kind, severity, reason, figures_before, figures_after = _classify(
            region, segments, relocated=index in relocated, heading_only=heading_only
        )

        changes.append(
            DiffChange(
                section=section,
                region=region,
                before=" ".join(before_words),
                after=" ".join(after_words),
                segments=segments,
                truncated=truncated,
                kind=kind,
                severity=severity,
                severity_reason=reason,
                values_before=figures_before,
                values_after=figures_after,
                theme=None,
                theme_id=None,
            )
        )

    # Cluster before ranking, so a change that recurs across the document can
    # be ranked on that fact - a threshold restated in four sections is more
    # of the document's story than a one-off rewording, and the old ranking
    # (any short diff containing a digit) had no way to know that.
    _cluster(changes)
    theme_sizes = Counter(c["theme_id"] for c in changes if c["theme_id"])

    changes.sort(
        key=lambda c: (
            _SEVERITY_RANK[c["severity"]],
            _KIND_RANK[c["kind"]],
            # A figure on both sides is a stated threshold actually moving,
            # not a number that merely appears near an edit.
            0 if (c["values_before"] and c["values_after"]) else 1,
            -theme_sizes[c["theme_id"]] if c["theme_id"] else 0,
            len(c["before"]) + len(c["after"]),
        )
    )
    return changes


def _select(changes: list[DiffChange]) -> list[DiffChange]:
    """Which changes to show, in rank order.

    Themes are admitted whole, before quotas are applied. A theme exists to say
    "this is one change, and here is everywhere it lands" - showing four of its
    five locations and cutting the fifth on a display quota turns the strongest
    finding in the diff into a row reading "one change, 1 location", which is
    both wrong and less useful than not grouping at all."""
    shown: Counter = Counter()
    selected: set[int] = set()

    for index, change in enumerate(changes):
        theme = change["theme_id"]
        if theme is None or index in selected:
            continue
        for member, other in enumerate(changes):
            if other["theme_id"] == theme:
                selected.add(member)
                shown[other["severity"]] += 1

    for index, change in enumerate(changes):
        severity = change["severity"]
        if index in selected or shown[severity] >= MAX_PER_SEVERITY[severity]:
            continue
        shown[severity] += 1
        selected.add(index)

    return [c for n, c in enumerate(changes) if n in selected]


def _locator(change: DiffChange) -> str:
    verb = (
        "new text in"
        if not change["before"]
        else "removed text in"
        if not change["after"]
        else "changed text in"
    )
    if change["section"]:
        return f"{verb} {change['section']}"
    return f"{verb.replace(' in', '')} (see excerpt)"


def _quote(change: DiffChange) -> str:
    """The verbatim evidence for one change, in the bracket notation the rest
    of the pipeline already reads. Built from the same segments the reviewer
    sees, so the audit trail and the rendered redline are the same text.

    The unchanged words *between* two edits belong to both sides and must
    appear in both: dropping them (which an earlier version did) reassembled
    the rule into a sentence neither document contains - "with a free float
    below above parameters ... where is expected meet minimum requirements" -
    which is worse than no quote at all in a citation whose whole job is to be
    checkable against the source."""
    segments = change["segments"]
    changed = [n for n, s in enumerate(segments) if s["op"] != "equal"]
    if not changed:
        return " ".join(s["text"] for s in segments)

    first, last = changed[0], changed[-1]
    lead = " ".join(s["text"] for s in segments[:first])
    tail = " ".join(s["text"] for s in segments[last + 1 :])
    middle = segments[first : last + 1]
    removed = " ".join(s["text"] for s in middle if s["op"] in ("delete", "equal"))
    added = " ".join(s["text"] for s in middle if s["op"] in ("insert", "equal"))

    if any(s["op"] == "delete" for s in middle) and any(s["op"] == "insert" for s in middle):
        body = f"[was: {removed}] [now: {added}]"
    elif added:
        body = f"[added: {added}]"
    else:
        body = f"[removed: {removed}]"
    return " ".join(part for part in (lead, body, tail) if part).strip()


def _citations(changes: list[DiffChange], document_path: str) -> list[SourceCitation]:
    """The evidence trail handed to the memo drafter and checked by
    citation_integrity. Administrative changes are excluded so a page
    footnote can never end up cited as a methodology change - unless they are
    all there is, in which case they're cited rather than reporting a
    document that demonstrably changed as unchanged."""
    substantive = [c for c in changes if c["severity"] != "administrative"]
    selected = substantive[:MAX_CITATIONS] or changes[:3]
    return [
        SourceCitation(document=document_path, locator=_locator(c), quote=_quote(c))
        for c in selected
    ]


def _summary(changes: list[DiffChange], shown: list[DiffChange]) -> str:
    """What the memo drafter and the eval see. States the full severity mix
    over the whole diff and how much of it is being shown, so neither a model
    nor a reader can mistake a display quota for the size of the change."""
    counts = Counter(c["severity"] for c in changes)
    parts = [
        f"{counts[key]} {key}"
        for key in ("material", "clarifying", "administrative")
        if counts[key]
    ]
    sentence = (
        f"{len(changes)} change(s) after stripping page headers/footers: {', '.join(parts)}."
    )
    if len(shown) < len(changes):
        sentence += f" Showing the {len(shown)} most significant."

    themes = Counter(c["theme"] for c in changes if c["theme"])
    for theme, members in themes.most_common(2):
        sections = {c["section"] for c in changes if c["theme"] == theme and c["section"]}
        sentence += (
            f" One recurring change - {theme} - accounts for {members} of them, "
            f"across {len(sections)} section(s): {', '.join(sorted(sections))}."
        )

    material = [c for c in shown if c["severity"] == "material"]
    if material:
        sentence += " Most material: " + "; ".join(
            f"{c['section'] or 'section not identified'} - {c['severity_reason']}"
            for c in material[:3]
        ) + "."
    return sentence


def _empty(summary: str, changed: bool) -> DiffResult:
    return DiffResult(
        changed=changed,
        summary=summary,
        citations=[],
        changes=[],
        totals={"material": 0, "clarifying": 0, "administrative": 0},
    )


def watcher(state: GraphState) -> GraphState:
    document_text = state.get("document_text", "")
    prior_text = state.get("prior_document_text")
    document_path = state.get("document_path", "current document")

    if not document_text:
        return {
            **state,
            "diff_result": _empty("No document text provided - nothing to diff.", False),
        }

    if not prior_text:
        return {
            **state,
            "diff_result": _empty(
                "No prior version supplied; treating full document as new content "
                "rather than diffing.",
                True,
            ),
        }

    changes = _build_changes(_document_map(prior_text), _document_map(document_text))
    if not changes:
        return {
            **state,
            "diff_result": _empty(
                "No textual differences found after stripping page headers/footers.", False
            ),
        }

    shown = _select(changes)
    counted = Counter(c["severity"] for c in changes)
    totals = {key: counted[key] for key in ("material", "clarifying", "administrative")}
    # How much of the document a reviewer actually has to re-read. On a
    # four-year version jump the raw material count runs into three figures;
    # the number of *sections* carrying one is the figure that scopes the work.
    totals["material_sections"] = len(
        {c["section"] for c in changes if c["severity"] == "material" and c["section"]}
    )
    return {
        **state,
        "diff_result": DiffResult(
            changed=True,
            summary=_summary(changes, shown),
            citations=_citations(changes, document_path),
            changes=shown,
            totals=totals,
        ),
    }
