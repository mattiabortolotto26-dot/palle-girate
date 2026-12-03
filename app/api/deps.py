from fastapi import HTTPException, Request

from .. import security
from ..db import tx

COOKIE_NAME = "pg_session"


def current_user(request: Request) -> dict | None:
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        return None
    with tx() as cur:
        return security.session_user(cur, raw)


def require_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(401, detail={"code": "LOGIN_RICHIESTO", "message": "Accedi per continuare."})
    return user


def require_socio(request: Request) -> dict:
    user = require_user(request)
    if user["role"] != "socio":
        raise HTTPException(403, detail={"code": "SOLO_SOCI",
                                         "message": "Gli amministratori prenotano dall'area admin."})
    return user


def require_admin(request: Request) -> dict:
    user = require_user(request)
    if user["role"] != "admin":
        raise HTTPException(403, detail={"code": "SOLO_ADMIN", "message": "Funzione riservata agli amministratori."})
    return user
