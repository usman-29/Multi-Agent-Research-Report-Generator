from __future__ import annotations

from typing import Any, Type

from langchain_core.language_models import BaseChatModel
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

from backend.core.config import settings
from backend.core.logging_config import get_logger

logger = get_logger(__name__)

_llm: BaseChatModel | None = None


def get_llm() -> BaseChatModel:
    global _llm
    if _llm is None:
        endpoint = HuggingFaceEndpoint(
            repo_id=settings.HF_MODEL_ID,
            huggingfacehub_api_token=settings.HUGGINGFACE_API_TOKEN,
            task="text-generation",
            max_new_tokens=settings.HF_MAX_NEW_TOKENS,
            temperature=settings.HF_TEMPERATURE,
            do_sample=True,
        )
        _llm = ChatHuggingFace(llm=endpoint, verbose=settings.DEBUG)
        logger.info("llm_initialized", model=settings.HF_MODEL_ID)
    return _llm


def get_structured_llm(schema: Type[Any]) -> Any:
    """Return an LLM bound to output `schema` as structured data."""
    return get_llm().with_structured_output(schema)
