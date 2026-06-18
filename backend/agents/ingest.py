"""
Ingest node — runs before planning.
Parses uploaded documents via Docling and fetches provided URLs,
then chunks and embeds everything into ChromaDB tagged with task_id.
"""
import uuid

from backend.agents.state import NexusState
from backend.core.logging_config import get_logger
from backend.ingestion.docling_parser import parse_document
from backend.memory.vector_store import get_vector_store
from backend.tools.fetch_url import fetch_url

logger = get_logger("ingest")

_URL_CHUNK = 800


async def ingest_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    doc_paths = state.get("input_document_paths") or []
    urls = state.get("input_urls") or []

    if not doc_paths and not urls:
        return {}

    store = get_vector_store()
    chunks: list[str] = []
    metas: list[dict] = []

    # Parse uploaded documents
    for path in doc_paths:
        for chunk in parse_document(path):
            chunks.append(chunk)
            metas.append({"task_id": task_id, "source": path, "type": "document"})

    # Fetch and chunk provided URLs
    for url in urls:
        result = await fetch_url(url)
        content = result.get("content", "")
        if not content:
            continue
        for i in range(0, len(content), _URL_CHUNK):
            chunk = content[i : i + _URL_CHUNK].strip()
            if chunk:
                chunks.append(chunk)
                metas.append({"task_id": task_id, "source": url, "type": "url"})

    if chunks:
        ids = [str(uuid.uuid4()) for _ in chunks]
        store.add(chunks, metadatas=metas, ids=ids)
        logger.info("ingest_done", task_id=task_id, chunks=len(chunks))

    return {}
