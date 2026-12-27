"""Optional API key: set API_KEY to require it in the X-API-Key header."""
import hmac
import logging
import os

from fastapi import Request
from fastapi.responses import JSONResponse

OPEN_PATHS = {"/health", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
log = logging.getLogger("uvicorn.error")


def warn_if_open():
    if not os.environ.get("API_KEY"):
        log.warning("API_KEY is not set, so anyone who can reach this API can use it.")


async def require_api_key(request: Request, call_next):
    key = os.environ.get("API_KEY")
    # Behind a proxy, uvicorn --root-path puts the prefix in front of the path.
    path = request.scope["path"].removeprefix(request.scope.get("root_path", ""))
    if key and path not in OPEN_PATHS:
        # Bytes, because compare_digest refuses text with accents.
        given = request.headers.get("X-API-Key", "").encode("latin-1")
        if not hmac.compare_digest(given, key.encode()):
            return JSONResponse({"detail": "Missing or wrong X-API-Key header"}, 401)
    return await call_next(request)
