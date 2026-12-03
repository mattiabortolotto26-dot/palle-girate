"""Soci, tessere, rinnovi e link monouso di attivazione (nessun invio email: SMTP assente)."""
from datetime import date, timedelta

import psycopg

from .. import clock, rules, security
from ..config import settings
from ..errors import Conflict, DomainError, NotFound
from . import audit


def current_card(cur, user_id: int) -> dict | None:
    return cur.execute(
        "SELECT * FROM memberships WHERE user_id = %s AND superseded_at IS NULL", (user_id,)
    ).fetchone()


def card_info(card: dict | None, today: date) -> dict | None:
    if not card:
        return None
    days_left = (card["expires_on"] - today).days
    valid = rules.card_valid_on(card["issued_on"], card["expires_on"], today)
    return {
        "card_number": card["card_number"],
        "card_label": f"{card['card_number']:05d}",
        "issued_on": card["issued_on"].isoformat(),
        "expires_on": card["expires_on"].isoformat(),
        "last_valid_day": (card["expires_on"] - timedelta(days=1)).isoformat(),
        "valid_today": valid,
        "days_left": days_left,
        "expiring_soon": valid and days_left <= settings.expiry_notice_days,
        "renewable": valid and days_left <= settings.renewal_window_days,
        "expired": today >= card["expires_on"],
    }


def _issue_token(cur, user_id: int, purpose: str, actor_id: int | None) -> str:
    now = clock.now()
    # un solo link valido alla volta: i precedenti non usati vengono revocati
    cur.execute(
        "UPDATE activation_tokens SET revoked_at = %s WHERE user_id = %s AND used_at IS NULL AND revoked_at IS NULL",
        (now, user_id),
    )
    raw, h = security.new_token()
    cur.execute(
        """INSERT INTO activation_tokens (user_id, purpose, token_hash, created_by, created_at, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (user_id, purpose, h, actor_id, now, now + timedelta(hours=settings.activation_ttl_hours)),
    )
    return raw


def create_member(cur, *, first_name: str, last_name: str, email: str, phone: str | None,
                  actor_id: int, issued_on: date | None = None, role: str = "socio") -> dict:
    issued_on = issued_on or clock.today()
    try:
        with cur.connection.transaction():  # savepoint: email duplicata → errore leggibile
            user = cur.execute(
                """INSERT INTO users (role, first_name, last_name, email, phone)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (role, first_name.strip(), last_name.strip(), email.strip(), phone),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise Conflict("EMAIL_GIA_REGISTRATA", "Esiste già un utente con questa email.")
    card = None
    if role == "socio":
        card = cur.execute(
            """INSERT INTO memberships (user_id, issued_on, expires_on, fee_cents, created_by)
               VALUES (%s, %s, %s, %s, %s) RETURNING *""",
            (user["id"], issued_on, rules.add_one_year(issued_on), settings.membership_fee_cents, actor_id),
        ).fetchone()
    token = _issue_token(cur, user["id"], "attivazione", actor_id)
    audit.log(cur, actor_id, "crea_socio", "users", user["id"],
              {"card_number": card and card["card_number"], "role": role})
    return {"user": user, "card": card, "token": token}


def renew(cur, user_id: int, actor_id: int) -> dict:
    """Rinnovo nell'ultimo mese di validità: +1 anno dalla vecchia scadenza (nessun giorno perso)."""
    cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
    card = current_card(cur, user_id)
    if not card:
        raise NotFound("TESSERA_ASSENTE", "Il socio non ha una tessera.")
    today = clock.today()
    if today >= card["expires_on"]:
        raise Conflict("TESSERA_SCADUTA",
                       "La tessera è scaduta: non si rinnova, va rilasciata una nuova tessera con nuovo numero.")
    days_left = (card["expires_on"] - today).days
    if days_left > settings.renewal_window_days:
        raise Conflict("RINNOVO_TROPPO_PRESTO",
                       f"Il rinnovo è possibile solo nell'ultimo mese di validità "
                       f"(da {(card['expires_on'] - timedelta(days=settings.renewal_window_days)):%d/%m/%Y}).")
    new_exp = rules.add_one_year(card["expires_on"])
    cur.execute("UPDATE memberships SET expires_on = %s WHERE id = %s", (new_exp, card["id"]))
    cur.execute(
        """INSERT INTO membership_renewals (membership_id, previous_expires_on, new_expires_on, fee_cents, renewed_by, renewed_at)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (card["id"], card["expires_on"], new_exp, settings.membership_fee_cents, actor_id, clock.now()),
    )
    cur.execute("UPDATE users SET expiry_notice_ack_at = NULL WHERE id = %s", (user_id,))
    audit.log(cur, actor_id, "rinnova_tessera", "memberships", card["id"],
              {"da": card["expires_on"].isoformat(), "a": new_exp.isoformat()})
    return current_card(cur, user_id)


def issue_new_card(cur, user_id: int, actor_id: int) -> dict:
    """Tessera scaduta (o assente): nuova tessera, nuovo numero progressivo. Il vecchio numero non torna mai in uso."""
    cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,))
    card = current_card(cur, user_id)
    today = clock.today()
    if card and today < card["expires_on"]:
        raise Conflict("TESSERA_ANCORA_VALIDA",
                       "La tessera è ancora valida: usa il rinnovo (consentito nell'ultimo mese).")
    if card:
        cur.execute("UPDATE memberships SET superseded_at = %s WHERE id = %s", (clock.now(), card["id"]))
    new = cur.execute(
        """INSERT INTO memberships (user_id, issued_on, expires_on, fee_cents, created_by)
           VALUES (%s, %s, %s, %s, %s) RETURNING *""",
        (user_id, today, rules.add_one_year(today), settings.membership_fee_cents, actor_id),
    ).fetchone()
    cur.execute("UPDATE users SET expiry_notice_ack_at = NULL WHERE id = %s", (user_id,))
    audit.log(cur, actor_id, "nuova_tessera", "memberships", new["id"],
              {"vecchio_numero": card and card["card_number"], "nuovo_numero": new["card_number"]})
    return new


def new_link(cur, user_id: int, actor_id: int) -> tuple[str, str]:
    user = cur.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
    if not user:
        raise NotFound("UTENTE_INESISTENTE", "Utente non trovato.")
    purpose = "reset" if user["activated_at"] else "attivazione"
    token = _issue_token(cur, user_id, purpose, actor_id)
    audit.log(cur, actor_id, f"link_{purpose}", "users", user_id, {})
    return token, purpose


def inspect_token(cur, raw: str) -> dict:
    row = cur.execute(
        """SELECT t.*, u.first_name, u.last_name, u.email FROM activation_tokens t
           JOIN users u ON u.id = t.user_id WHERE t.token_hash = %s""",
        (security.token_hash(raw),),
    ).fetchone()
    if not row:
        raise NotFound("LINK_NON_VALIDO", "Link non valido.")
    if row["used_at"]:
        raise Conflict("LINK_GIA_USATO", "Questo link è già stato utilizzato. Chiedi un nuovo link all'amministratore.")
    if row["revoked_at"]:
        raise Conflict("LINK_REVOCATO", "Questo link è stato sostituito da uno più recente.")
    if row["expires_at"] <= clock.now():
        raise Conflict("LINK_SCADUTO", "Il link è scaduto. Chiedi un nuovo link all'amministratore.")
    return row


def consume_token(cur, raw: str, password: str, confirm: str) -> dict:
    security.validate_new_password(password, confirm)
    row = inspect_token(cur, raw)
    # lock della riga del token: due click simultanei → uno solo va a buon fine
    locked = cur.execute(
        "SELECT * FROM activation_tokens WHERE id = %s AND used_at IS NULL FOR UPDATE", (row["id"],)
    ).fetchone()
    if not locked:
        raise Conflict("LINK_GIA_USATO", "Questo link è già stato utilizzato.")
    now = clock.now()
    cur.execute("UPDATE activation_tokens SET used_at = %s WHERE id = %s", (now, row["id"]))
    cur.execute(
        "UPDATE users SET password_hash = %s, activated_at = coalesce(activated_at, %s) WHERE id = %s",
        (security.hash_password(password), now, row["user_id"]),
    )
    cur.execute("DELETE FROM sessions WHERE user_id = %s", (row["user_id"],))
    audit.log(cur, row["user_id"], f"uso_link_{row['purpose']}", "users", row["user_id"], {})
    return cur.execute("SELECT * FROM users WHERE id = %s", (row["user_id"],)).fetchone()


def activation_url(token: str, base: str) -> str:
    base = (settings.public_base_url or base).rstrip("/")
    return f"{base}/#/attiva/{token}"


def check_can_book_on(cur, user_id: int, day: date) -> dict:
    card = current_card(cur, user_id)
    if not card:
        raise DomainError("TESSERA_ASSENTE", "Per prenotare serve una tessera di socio valida.", 403)
    if not rules.card_valid_on(card["issued_on"], card["expires_on"], day):
        if day >= card["expires_on"]:
            raise DomainError(
                "TESSERA_NON_VALIDA_ALLA_DATA",
                f"La tua tessera n. {card['card_number']:05d} scade il {card['expires_on']:%d/%m/%Y} "
                f"e non sarà valida il {day:%d/%m/%Y}. Rinnovala al banchetto prima di prenotare per quella data.",
                403,
            )
        raise DomainError("TESSERA_NON_ANCORA_VALIDA", "La tessera non è ancora valida per quella data.", 403)
    return card
