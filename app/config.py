"""Configurazione da variabili d'ambiente (vedi .env.example)."""
import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "si", "sì")


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get(
        "DATABASE_URL", "postgresql://pallegirate:pallegirate@localhost:5432/pallegirate"
    )
    timezone: str = os.environ.get("APP_TIMEZONE", "Europe/Rome")
    # Regole di business parametriche (il committente: "oggi 14, domani magari 30")
    booking_window_days: int = _int("BOOKING_WINDOW_DAYS", 14)
    max_active_bookings: int = _int("MAX_ACTIVE_BOOKINGS", 3)
    expiry_notice_days: int = _int("EXPIRY_NOTICE_DAYS", 30)
    renewal_window_days: int = _int("RENEWAL_WINDOW_DAYS", 30)
    membership_fee_cents: int = _int("MEMBERSHIP_FEE_CENTS", 1000)
    # Sicurezza
    activation_ttl_hours: int = _int("ACTIVATION_TTL_HOURS", 168)
    session_ttl_hours: int = _int("SESSION_TTL_HOURS", 12)
    password_pepper: str = os.environ.get("PASSWORD_PEPPER", "")
    cookie_secure: bool = _bool("COOKIE_SECURE", False)
    public_base_url: str = os.environ.get("PUBLIC_BASE_URL", "")
    db_pool_max: int = _int("DB_POOL_MAX", 20)


settings = Settings()
