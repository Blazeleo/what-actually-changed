"""Thin OpenAI wrapper used by applicability_screen and memo_drafter.

Deliberately not routed through LangChain's chat-model abstraction: these
are two plain structured-JSON calls, and the direct OpenAI SDK keeps the
LLM boundary small and easy to swap providers on later without dragging a
second abstraction layer through the graph nodes. LangGraph remains the
orchestration layer; this module is just the model call underneath it.

Every call is logged (variant id, model, latency, success/failure) per the
Phase 8 structured-logging requirement, and every failure is raised as
LLMError rather than swallowed - callers decide how to surface it, but
nothing here silently returns a guess.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("index_copilot.llm")

DEFAULT_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
DEFAULT_EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


class LLMError(Exception):
    """Raised on any LLM call failure: missing key, API error, or a
    response that doesn't parse as the expected JSON shape. Callers must
    catch this and surface an explicit failure state - never fall back to
    inventing an answer."""


@dataclass
class LLMResult:
    data: dict[str, Any]
    variant: str
    model: str
    latency_ms: int


def is_configured() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def _build_client():
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - dependency always declared
        raise LLMError(f"openai package not installed: {exc}") from exc

    base_url = os.environ.get("OPENAI_BASE_URL")
    return OpenAI(base_url=base_url) if base_url else OpenAI()


def embed(texts: list[str], model: str | None = None) -> list[list[float]]:
    """Embed a batch of texts. Raises LLMError on any failure - callers
    (vector_store.py) must not silently index a zero vector or skip a
    chunk on a failed call."""
    if not is_configured():
        raise LLMError("OPENAI_API_KEY is not set - see .env.example")

    from openai import APIError

    client = _build_client()
    model = model or DEFAULT_EMBEDDING_MODEL

    start = time.monotonic()
    try:
        response = client.embeddings.create(model=model, input=texts)
    except APIError as exc:
        logger.error("embedding_call_failed model=%s count=%d error=%s", model, len(texts), exc)
        raise LLMError(f"Embedding call failed: {exc}") from exc

    latency_ms = int((time.monotonic() - start) * 1000)
    logger.info("embedding_call_ok model=%s count=%d latency_ms=%d", model, len(texts), latency_ms)
    return [item.embedding for item in response.data]


def call_structured(
    *,
    node: str,
    variant: str,
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
) -> LLMResult:
    """Call the LLM and parse a JSON object out of the response.

    Raises LLMError on any failure: no API key configured, network/API
    error, or a response that isn't valid JSON. Retries once on a
    transient API error before giving up.
    """
    if not is_configured():
        raise LLMError("OPENAI_API_KEY is not set - see .env.example")

    from openai import APIError

    client = _build_client()
    model = model or DEFAULT_MODEL

    attempts = 0
    last_exc: Exception | None = None
    while attempts < 2:
        attempts += 1
        start = time.monotonic()
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0,
            )
        except APIError as exc:
            last_exc = exc
            logger.warning(
                "llm_call_failed node=%s variant=%s model=%s attempt=%d error=%s",
                node, variant, model, attempts, exc,
            )
            continue

        latency_ms = int((time.monotonic() - start) * 1000)
        raw = response.choices[0].message.content or ""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error(
                "llm_call_unparseable node=%s variant=%s model=%s raw=%r",
                node, variant, model, raw[:500],
            )
            raise LLMError(f"Response was not valid JSON: {exc}") from exc

        logger.info(
            "llm_call_ok node=%s variant=%s model=%s latency_ms=%d",
            node, variant, model, latency_ms,
        )
        return LLMResult(data=data, variant=variant, model=model, latency_ms=latency_ms)

    raise LLMError(f"LLM call failed after {attempts} attempt(s): {last_exc}")
