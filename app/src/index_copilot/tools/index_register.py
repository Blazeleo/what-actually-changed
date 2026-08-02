"""Loads the fictional firm's index register.

Plain file read for now. docs/design/brief.md names "the applicability screen's index
register lookup" as one of three tools to wrap as an MCP server in Phase 5 -
this function is that lookup's implementation, kept separate from the node
so the Phase 5 wrapping doesn't require touching applicability_screen.py.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

REGISTER_PATH = (
    Path(__file__).resolve().parents[3] / "corpus/internal_ops/index_register.md"
)


@lru_cache(maxsize=1)
def load_index_register() -> str:
    return REGISTER_PATH.read_text()
