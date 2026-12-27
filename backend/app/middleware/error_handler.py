"""Safe global exception handlers that never leak internal paths or tracebacks."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.utils.logging_config import get_logger

logger = get_logger("error_handler")


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers for safe API error responses."""

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        logger.warning("Validation error", extra={"extra_data": {"path": request.url.path, "error": str(exc)}})
        return JSONResponse(
            status_code=400,
            content={"error": "bad_request", "detail": "Invalid request parameters."},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled server error", exc_info=exc, extra={"extra_data": {"path": request.url.path}})
        return JSONResponse(
            status_code=500,
            content={"error": "internal_server_error", "detail": "An unexpected internal error occurred."},
        )
