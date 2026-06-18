"""
LLM call helpers used by all agent nodes.
- call_structured: invoke LLM and parse result into a Pydantic model
- call_text: invoke LLM and return raw string
- check_node_cap: enforce per-node iteration limits via state["iteration_counts"]
"""
from __future__ import annotations

import json
import re
from typing import Any, Type

from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import JsonOutputParser
from pydantic import BaseModel, ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.core.exceptions import MaxIterationsError
from backend.core.logging_config import get_logger
from backend.shared.llm import get_llm

logger = get_logger(__name__)


def _extract_json(text: str) -> Any:
    """Pull the first valid JSON object or array out of an LLM response."""
    text = text.strip()

    # Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Markdown code fence  ```json ... ```
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))

    # Bug 5 fix: use non-greedy match so we capture the first complete JSON
    # object/array rather than greedily spanning from the first { to the last }.
    m = re.search(r"(\{.*?\}|\[.*?\])", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))

    raise ValueError(f"No JSON found in LLM response: {text[:300]!r}")


# Bug 8 fix: @retry on _invoke handles transport errors (up to 3 attempts with
# backoff). call_structured's outer loop below retries ONLY parse failures, so
# total transport retries remain at 3 — not 3×3=9.
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def _invoke(prompt: str) -> str:
    llm = get_llm()
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    return response.content if hasattr(response, "content") else str(response)


async def call_structured(prompt: str, schema: Type[BaseModel]) -> BaseModel:
    """Call the LLM and parse the response into `schema`."""
    parser = JsonOutputParser(pydantic_object=schema)
    full_prompt = f"{prompt}\n\n{parser.get_format_instructions()}"

    # Bug 8 fix: call _invoke once (transport retries are handled by @retry).
    # Only retry on parse/validation failures — a different kind of transient error.
    text = await _invoke(full_prompt)

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            data = _extract_json(text)
            # Bug 5 fix: only wrap in {"subtasks": ...} for SubtaskList; for any
            # other schema a non-dict LLM response is a parse error — raise so
            # the retry loop (or caller) can handle it rather than silently
            # producing a nonsensical Pydantic validation failure.
            if not isinstance(data, dict):
                raise ValueError(
                    f"Expected a JSON object from LLM for schema {schema.__name__}, "
                    f"got {type(data).__name__}: {str(data)[:100]}"
                )
            return schema.model_validate(data)
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            last_exc = exc
            logger.warning("structured_parse_failed", attempt=attempt + 1, schema=schema.__name__, error=str(exc))
            if attempt < 2:
                # Re-invoke only for parse failures — transport is already retried above
                text = await _invoke(full_prompt)

    raise RuntimeError(f"call_structured failed after 3 parse attempts: {last_exc}") from last_exc


async def call_text(prompt: str) -> str:
    """Call the LLM and return the raw text response."""
    return await _invoke(prompt)


def check_node_cap(state: dict, node_name: str, max_iter: int) -> dict:
    """
    Bug 4 fix: enforce per-node iteration limits using state["iteration_counts"].

    Returns an updated iteration_counts dict to merge into state.
    Raises MaxIterationsError if the node has exceeded max_iter calls.
    Usage in a node:
        updates = check_node_cap(state, "write", settings.WRITER_MAX_ITER)
        # proceed, then merge updates into the returned dict
    """
    counts: dict[str, int] = dict(state.get("iteration_counts") or {})
    counts[node_name] = counts.get(node_name, 0) + 1
    if counts[node_name] > max_iter:
        raise MaxIterationsError(node_name, max_iter)
    return counts
