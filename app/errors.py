"""Generic client-facing errors (Exercise 10, group H).

Exception texts can contain internal paths, ffmpeg stderr or library
details. Clients only get a fixed message; the details are logged on the
server (`docker compose logs api`).
"""
import logging

from fastapi import HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("app")


def public_error(status_code: int, message: str, exc: Exception) -> HTTPException:
    """Log `exc` with details and return an HTTPException with only `message`."""
    logger.warning("%s (HTTP %s): %s: %s", message, status_code, type(exc).__name__, exc,
                   exc_info=status_code >= 500)
    return HTTPException(status_code=status_code, detail=message)


async def validation_error_handler(request: Request, exc: RequestValidationError):
    """422 answers without the echoed input.

    FastAPI's default 422 body repeats the whole invalid input back (0.4 MB
    for a 10,001-pixel list); keep only where and why validation failed.
    """
    errors = [{k: v for k, v in err.items() if k not in ("input", "url")}
              for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})
