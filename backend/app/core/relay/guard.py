"""Garde du poste relais : seules les saisies qu'il sait renvoyer sont admises."""
from __future__ import annotations

import re

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.relay import state

#: Écritures possibles sur un poste relais, avec ou sans internet.
_WRITES = [
    re.compile(pattern) for pattern in (
        r"(POST) /core/auth/(login|select-agency|refresh|logout)",
        r"(POST) /core/relay/local/(pair|sync)",
        r"(POST) /crm/partners",
        r"(PUT) /crm/partners/\d+",
        r"(POST) /crm/partners/\d+/(contacts|override)",
        r"(POST) /crm/sites",
        r"(POST) /sales/quotes",
        r"(PUT) /sales/quotes/\d+",
    )
]
_SAFE = {"GET", "HEAD", "OPTIONS"}

MESSAGE = (
    "Cette action n'est pas encore possible sur le poste relais : "
    "faites-la dans l'ERP en ligne."
)


def allowed(method: str, path: str) -> bool:
    if method in _SAFE:
        return True
    route = f"{method} {path.removeprefix(settings.api_v1_prefix).rstrip('/')}"
    return any(pattern.fullmatch(route) for pattern in _WRITES)


async def relay_guard(request: Request, call_next):  # noqa: ANN001, ANN201
    if state.is_relay() and not allowed(request.method, request.url.path):
        return JSONResponse({"detail": MESSAGE}, status_code=409)
    return await call_next(request)
