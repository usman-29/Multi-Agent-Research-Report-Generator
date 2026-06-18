from __future__ import annotations

from typing import Any

import httpx
from bs4 import BeautifulSoup

from backend.core.logging_config import get_logger

logger = get_logger(__name__)

_HEADERS = {"User-Agent": "NEXUS-Research-Agent/1.0"}
_TIMEOUT = 15.0
_MAX_CHARS = 8_000


async def fetch_url(url: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=_TIMEOUT) as client:
            response = await client.get(url, headers=_HEADERS)
            response.raise_for_status()

        if "text/html" in response.headers.get("content-type", ""):
            soup = BeautifulSoup(response.text, "lxml")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            text = " ".join(soup.get_text(separator=" ").split())
        else:
            text = response.text

        text = text[:_MAX_CHARS]
        logger.info("fetch_url_ok", url=url, chars=len(text))
        return {"url": url, "content": text, "status_code": response.status_code}
    except Exception as exc:
        logger.error("fetch_url_failed", url=url, error=str(exc))
        return {"url": url, "content": "", "error": str(exc)}
