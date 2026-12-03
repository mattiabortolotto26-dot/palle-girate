"""Login/logout e uso del link monouso di attivazione."""
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from .. import security
from ..config import settings
from ..db import tx
from ..errors import DomainError
from ..services import members
from .deps import COOKIE_NAME

router = APIRouter(prefix="/api", tags=["autenticazione"])


class LoginIn(BaseModel):
    identifier: str = Field(..., description="Email oppure numero di tessera", examples=["giulia.rossi@example.it"])
    password: str


class ActivationIn(BaseModel):
    password: str
    password_confirm: str


def _find_user(cur, identifier: str):
    ident = identifier.strip()
    if ident.isdigit():
        return cur.execute(
            "SELECT u.* FROM users u JOIN memberships m ON m.user_id = u.id "
            "WHERE m.card_number = %s AND m.superseded_at IS NULL",
            (int(ident),),
        ).fetchone()
    return cur.execute("SELECT * FROM users WHERE email = %s", (ident,)).fetchone()


@router.post("/auth/login", summary="Accesso con email (o n. tessera) e password")
def login(body: LoginIn, response: Response):
    with tx() as cur:
        user = _find_user(cur, body.identifier)
        ok = security.verify_password(user["password_hash"] if user else None, body.password)
        if not user or not ok or user["is_disabled"]:
            raise DomainError("CREDENZIALI_ERRATE", "Email/tessera o password non corretti.", 401)
        token = security.create_session(cur, user["id"])
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600, path="/",
    )
    return {"id": user["id"], "role": user["role"], "first_name": user["first_name"]}


@router.post("/auth/logout", summary="Chiude la sessione")
def logout(request: Request, response: Response):
    with tx() as cur:
        security.delete_session(cur, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/activation/{token}", summary="Verifica un link monouso (senza consumarlo)")
def check_activation(token: str):
    with tx() as cur:
        row = members.inspect_token(cur, token)
    return {"purpose": row["purpose"], "first_name": row["first_name"], "last_name": row["last_name"],
            "email": row["email"]}


@router.post("/activation/{token}", summary="Imposta la password e consuma il link (una sola volta)")
def use_activation(token: str, body: ActivationIn):
    with tx() as cur:
        user = members.consume_token(cur, token, body.password, body.password_confirm)
    return {"ok": True, "email": user["email"]}
