from __future__ import annotations

import uuid

import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.core.config import settings
from backend.core.logging_config import get_logger

logger = get_logger(__name__)


class VectorStore:
    def __init__(self) -> None:
        self._client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("vector_store_ready", collection=settings.CHROMA_COLLECTION_NAME)

    def add(
        self,
        documents: list[str],
        metadatas: list[dict] | None = None,
        ids: list[str] | None = None,
    ) -> None:
        if not documents:
            return
        ids = ids or [str(uuid.uuid4()) for _ in documents]
        metadatas = metadatas or [{} for _ in documents]
        self._collection.add(documents=documents, metadatas=metadatas, ids=ids)
        logger.info("docs_added", count=len(documents))

    def search(self, query: str, k: int = 5, where: dict | None = None) -> list[dict]:
        total = self._collection.count()
        if total == 0:
            return []
        kwargs: dict = {"query_texts": [query], "n_results": min(k, total)}
        if where:
            kwargs["where"] = where
        results = self._collection.query(**kwargs)
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        return [
            {"content": doc, "metadata": meta, "distance": dist}
            for doc, meta, dist in zip(docs, metas, distances)
        ]

    def delete_by_task(self, task_id: str) -> None:
        self._collection.delete(where={"task_id": task_id})

    def count(self) -> int:
        return self._collection.count()


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
