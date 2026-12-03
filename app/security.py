"""Password (Argon2id + pepper opzionale), token monouso e sessioni."""
import hashlib
import hmac
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from . import clock
from .config import settings
from .errors import DomainError

# Argon2id, parametri raccomandati OWASP/RFC 9106 (64 MiB, 3 iterazioni, 4 lanes, salt casuale 16 byte).
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)

MIN_PASSWORD_LEN = 8


def _peppered(password: str) -> str:
    """Il pepper (segreto lato server, non nel DB) viene applicato con HMAC-SHA256 prima di Argon2."""
    if not settings.password_pepper:
        return password
    return hmac.new(settings.password_pepper.encode(), password.encode(), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    return _hasher.hash(_peppered(password))


def verify_password(stored_hash: str | None, password: str) -> bool:
    if not stored_hash:
        # lavoro fittizio per non rivelare via timing se l'account esiste
        _hasher.hash("dummy-password")
        return False
    try:
        return _hasher.verify(stored_hash, _peppered(password))
    except (VerificationError, InvalidHashError):
        return False


def validate_new_password(password: str, confirm: str) -> None:
    if password != confirm:
        raise DomainError("PASSWORD_DIVERSE", "Le due password non coincidono.")
    if len(password) < MIN_PASSWORD_LEN:
        raise DomainError("PASSWORD_CORTA", f"La password deve avere almeno {MIN_PASSWORD_LEN} caratteri.")
    if password.strip() != password or not password.strip():
        raise DomainError("PASSWORD_NON_VALIDA", "La password non può iniziare o finire con spazi.")


def new_token() -> tuple[str, str]:
    """Ritorna (token in chiaro da consegnare, hash SHA-256 da salvare)."""
    raw = secrets.token_urlsafe(32)
    return raw, token_hash(raw)


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# ------------------------------------------------------------------ sessioni
def create_session(cur, user_id: int) -> str:
    raw, h = new_token()
    now = clock.now()
    cur.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (%s, %s, %s, %s)",
        (h, user_id, now, now + timedelta(hours=settings.session_ttl_hours)),
    )
    return raw


def session_user(cur, raw: str | None):
    if not raw:
        return None
    return cur.execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = %s AND s.expires_at > %s AND NOT u.is_disabled""",
        (token_hash(raw), clock.now()),
    ).fetchone()


def delete_session(cur, raw: str | None) -> None:
    if raw:
        cur.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash(raw),))
