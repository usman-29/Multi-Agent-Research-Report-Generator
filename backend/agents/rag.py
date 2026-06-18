"""
RAG node — semantic retrieval from ChromaDB after ingestion and research.
Queries the vector store with the original goal to surface the most
relevant chunks across all embedded sources (documents + web content).
"""
from backend.agents.state import NexusState
from backend.core.logging_config import get_logger
from backend.memory.vector_store import get_vector_store

logger = get_logger("rag")

_TOP_K = 8


async def rag_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    store = get_vector_store()

    if store.count() == 0:
        logger.info("vector_store_empty", task_id=task_id)
        return {"retrieved_context": []}

    goal = state.get("input_text") or ""
    results = store.search(goal, k=_TOP_K, where={"task_id": task_id})

    logger.info("rag_done", task_id=task_id, retrieved=len(results))
    return {"retrieved_context": results}
