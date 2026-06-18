from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.api.ws_manager import manager
from backend.core.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)


@router.websocket("/{task_id}")
async def task_stream(task_id: str, websocket: WebSocket) -> None:
    await manager.connect(task_id, websocket)
    try:
        await manager.send_event(task_id, "connected", {"task_id": task_id})
        while True:
            await websocket.receive_text()  # keep alive; client sends pings
    except WebSocketDisconnect:
        await manager.disconnect(task_id, websocket)
    except Exception as exc:
        logger.error("ws_error", task_id=task_id, error=str(exc))
        await manager.disconnect(task_id, websocket)
