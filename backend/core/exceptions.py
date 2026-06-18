from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class NexusError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class TaskNotFoundError(NexusError):
    def __init__(self, task_id: str) -> None:
        super().__init__(f"Task '{task_id}' not found.", status_code=404)


class FileTooLargeError(NexusError):
    def __init__(self, filename: str, max_mb: int) -> None:
        super().__init__(f"'{filename}' exceeds the {max_mb} MB limit.", status_code=413)


class UnsupportedFileTypeError(NexusError):
    def __init__(self, filename: str, allowed: list[str]) -> None:
        super().__init__(
            f"'{filename}' type not allowed. Accepted: {', '.join(allowed)}",
            status_code=415,
        )


class GuardrailBlockedError(NexusError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"Input blocked: {reason}", status_code=400)


class MaxIterationsError(NexusError):
    def __init__(self, agent_name: str, max_iter: int) -> None:
        super().__init__(
            f"Agent '{agent_name}' hit max iterations ({max_iter}).",
            status_code=500,
        )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NexusError)
    async def nexus_error_handler(request: Request, exc: NexusError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "type": type(exc).__name__},
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"error": "An unexpected error occurred.", "type": "InternalServerError"},
        )
