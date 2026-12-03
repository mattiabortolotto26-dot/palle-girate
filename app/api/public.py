"""Endpoint pubblici: consultabili senza login."""
from datetime import date, timedelta

from fastapi import APIRouter, Query

from .. import clock
from ..config import settings
from ..db import tx
from ..errors import DomainError
from ..services import bookings

router = APIRouter(prefix="/api", tags=["pubblico"])


def _check_view_date(day: date) -> None:
    today = clock.today()
    if not (today - timedelta(days=60) <= day <= today + timedelta(days=settings.booking_window_days + 30)):
        raise DomainError("DATA_FUORI_INTERVALLO", "Data non consultabile.")


@router.get("/config", summary="Parametri pubblici delle regole")
def get_config():
    today = clock.today()
    return {
        "today": today.isoformat(),
        "now": clock.now().isoformat(timespec="minutes"),
        "booking_window_days": settings.booking_window_days,
        "window_last_day": (today + timedelta(days=settings.booking_window_days)).isoformat(),
        "max_active_bookings": settings.max_active_bookings,
        "opening": "09:00",
        "closing": "23:00",
        "step_minutes": 15,
        "membership_fee_cents": settings.membership_fee_cents,
    }


@router.get("/sports", summary="Sport, campi, durate, orari limite e tariffe")
def list_sports():
    with tx() as cur:
        return bookings.sports_catalog(cur)


@router.get("/board", summary="Bacheca generale: occupazione di tutti i campi in una data")
def get_board(day: date = Query(None, alias="date")):
    day = day or clock.today()
    _check_view_date(day)
    with tx() as cur:
        return bookings.board(cur, day)


@router.get("/courts/{slug}/slots", summary="Bacheca del singolo campo: orari di inizio validi e loro stato")
def get_slots(slug: str, day: date = Query(None, alias="date")):
    day = day or clock.today()
    _check_view_date(day)
    with tx() as cur:
        return bookings.slots(cur, slug, day)
