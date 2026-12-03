"""Orologio dell'applicazione (ora locale della struttura). Sostituibile nei test."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .config import settings

_override: datetime | None = None


def now() -> datetime:
    """Ora locale naive (senza tzinfo), al secondo."""
    if _override is not None:
        return _override
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None, microsecond=0)


def today() -> date:
    return now().date()


def set_now(value: datetime | None) -> None:
    global _override
    _override = value
