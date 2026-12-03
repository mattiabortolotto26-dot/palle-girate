"""Area del socio autenticato."""
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import clock
from ..config import settings
from ..db import tx
from ..services import bookings, members, notices, penalties
from .deps import current_user, require_socio, require_user

router = APIRouter(prefix="/api", tags=["socio"])


class BookingIn(BaseModel):
    court_id: int
    date: date
    start: time = Field(..., description="Orario di inizio HH:MM, a scaglioni di 15 minuti", examples=["18:30"])


def profile(cur, user: dict) -> dict:
    out = {
        "id": user["id"], "role": user["role"], "first_name": user["first_name"],
        "last_name": user["last_name"], "email": user["email"],
    }
    if user["role"] == "socio":
        now = clock.now()
        out["card"] = members.card_info(members.current_card(cur, user["id"]), now.date())
        out["standing"] = penalties.standing(cur, user["id"])
        out["active_bookings"] = bookings.active_future_count(cur, user["id"], now)
        out["max_active_bookings"] = settings.max_active_bookings
    return out


@router.get("/session", summary="Utente corrente, oppure null se non autenticato (nessun errore 401)")
def session(request: Request):
    user = current_user(request)
    if not user:
        return {"user": None}
    with tx() as cur:
        return {"user": profile(cur, user)}


@router.get("/me", summary="Profilo, tessera, stato penalità e contatore prenotazioni attive")
def me(user: dict = Depends(require_user)):
    with tx() as cur:
        return profile(cur, user)


@router.get("/me/notices", summary="Avvisi in-app (scadenza tessera, ammonizione, cartellino rosso)")
def my_notices(user: dict = Depends(require_user)):
    with tx() as cur:
        return notices.for_user(cur, user)


@router.post("/me/notices/tessera_in_scadenza/ack", summary="Il socio chiude l'avviso di scadenza")
def ack_expiry(user: dict = Depends(require_socio)):
    with tx() as cur:
        notices.ack_expiry(cur, user["id"])
    return {"ok": True}


@router.get("/me/bookings", summary="Prenotazioni del socio (future e passate)")
def my_bookings(user: dict = Depends(require_socio)):
    with tx() as cur:
        return bookings.user_bookings(cur, user["id"])


@router.post("/bookings", status_code=201, summary="Prenota un campo (socio)",
             responses={409: {"description": "Slot occupato o limite prenotazioni raggiunto"},
                        403: {"description": "Tessera non valida alla data o cartellino rosso"},
                        422: {"description": "Orario non valido (scaglioni, limite sport, finestra 14 giorni)"}})
def book(body: BookingIn, user: dict = Depends(require_socio)):
    return bookings.create_member_booking(
        user_id=user["id"], court_id=body.court_id,
        starts_at=datetime.combine(body.date, body.start), actor_id=user["id"],
    )
