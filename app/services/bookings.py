"""Prenotazioni: creazione atomica, cambio stato, bacheca pubblica.

Concorrenza (regola critica): ogni creazione avviene in UNA transazione che
  1. blocca la riga del socio   (SELECT ... FOR UPDATE)  → serializza il limite "max 3 attive";
  2. blocca la riga del campo   (SELECT ... FOR UPDATE)  → serializza le prenotazioni sullo stesso campo;
  3. verifica sovrapposizioni e inserisce;
  4. il vincolo EXCLUDE di PostgreSQL rifiuta comunque qualsiasi sovrapposizione residua.
Ordine dei lock sempre: utente → campo (nessun deadlock).
"""
from datetime import date, datetime, timedelta

import psycopg

from .. import clock, rules
from ..config import settings
from ..db import tx
from ..errors import Conflict, DomainError, Forbidden, NotFound
from . import audit, members, penalties

SLOT_TAKEN_MSG = "Lo slot è appena stato prenotato da un altro utente. Scegli un altro orario."


def sport_rule(row: dict) -> rules.SportRule:
    return rules.SportRule(row["code"], row["name"], row["duration_min"], row["last_start"], row["price_cents"])


def _court(cur, court_id: int, lock: bool) -> dict:
    sql = """SELECT c.id AS court_id, c.slug, c.name AS court_name, s.*
             FROM courts c JOIN sports s ON s.code = c.sport_code WHERE c.id = %s"""
    if lock:
        sql += " FOR UPDATE OF c"
    row = cur.execute(sql, (court_id,)).fetchone()
    if not row:
        raise NotFound("CAMPO_INESISTENTE", "Campo non trovato.")
    return row


def court_by_slug(cur, slug: str) -> dict:
    row = cur.execute("SELECT id FROM courts WHERE slug = %s", (slug,)).fetchone()
    if not row:
        raise NotFound("CAMPO_INESISTENTE", "Campo non trovato.")
    return _court(cur, row["id"], lock=False)


def _overlapping(cur, court_id: int, start: datetime, end: datetime) -> dict | None:
    return cur.execute(
        """SELECT id FROM bookings
           WHERE court_id = %s AND status <> 'cancellata'
             AND tsrange(starts_at, ends_at, '[)') && tsrange(%s, %s, '[)')
           LIMIT 1""",
        (court_id, start, end),
    ).fetchone()


def active_future_count(cur, user_id: int, now: datetime) -> int:
    """Prenotazioni future attive = non ancora iniziate, non cancellate né no-show."""
    return cur.execute(
        """SELECT count(*) AS n FROM bookings
           WHERE user_id = %s AND status IN ('da_pagare','pagata') AND starts_at > %s""",
        (user_id, now),
    ).fetchone()["n"]


def _insert(cur, **v) -> dict:
    try:
        with cur.connection.transaction():  # savepoint per intercettare il vincolo EXCLUDE
            return cur.execute(
                """INSERT INTO bookings (court_id, kind, user_id, label, starts_at, ends_at, status,
                                         price_cents, created_by, created_at, admin_note)
                   VALUES (%(court_id)s, %(kind)s, %(user_id)s, %(label)s, %(starts_at)s, %(ends_at)s,
                           %(status)s, %(price_cents)s, %(created_by)s, %(created_at)s, %(admin_note)s)
                   RETURNING *""",
                v,
            ).fetchone()
    except psycopg.errors.ExclusionViolation:
        raise Conflict("SLOT_OCCUPATO", SLOT_TAKEN_MSG)


def create_member_booking(*, user_id: int, court_id: int, starts_at: datetime, actor_id: int) -> dict:
    """Prenotazione di un socio (fatta dal socio stesso o dall'admin per suo conto)."""
    now = clock.now()
    with tx() as cur:
        # 1) lock socio
        user = cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,)).fetchone()
        if not user or user["role"] != "socio":
            raise NotFound("SOCIO_INESISTENTE", "Socio non trovato.")
        if user["is_disabled"]:
            raise Forbidden("ACCOUNT_DISABILITATO", "Account disabilitato.")
        # 2) lock campo
        court = _court(cur, court_id, lock=True)
        sport = sport_rule(court)
        ends_at = rules.check_member_start(sport, starts_at, now, settings.booking_window_days)
        # tessera valida NEL GIORNO della prenotazione
        members.check_can_book_on(cur, user_id, starts_at.date())
        # cartellino rosso
        st = penalties.standing(cur, user_id)
        if not st["can_book"]:
            raise Forbidden(
                "CARTELLINO_ROSSO",
                "Cartellino rosso: le nuove prenotazioni sono sospese finché non regolarizzi i pagamenti "
                "con l'amministratore. Le prenotazioni già fatte restano valide.",
            )
        # limite prenotazioni future attive
        if active_future_count(cur, user_id, now) >= settings.max_active_bookings:
            raise Conflict(
                "LIMITE_PRENOTAZIONI",
                f"Hai già {settings.max_active_bookings} prenotazioni future attive: è il massimo consentito.",
            )
        # 3) sovrapposizioni (anche parziali)
        if _overlapping(cur, court_id, starts_at, ends_at):
            raise Conflict("SLOT_OCCUPATO", "Lo slot si sovrappone (anche in parte) a una prenotazione esistente.")
        booking = _insert(
            cur, court_id=court_id, kind="socio", user_id=user_id, label=None, starts_at=starts_at,
            ends_at=ends_at, status="da_pagare", price_cents=sport.price_cents, created_by=actor_id,
            created_at=now, admin_note=None,
        )
        if actor_id != user_id:
            audit.log(cur, actor_id, "prenota_per_socio", "bookings", booking["id"], {"socio": user_id})
        return _decorate(booking, court)


def create_internal_block(*, court_id: int, starts_at: datetime, ends_at: datetime, label: str, actor_id: int) -> dict:
    """Blocco per attività interne (es. allenamento Pulcini 14–18): solo admin, durata libera a scaglioni di 15'."""
    now = clock.now()
    if not label or not label.strip():
        raise DomainError("ETICHETTA_OBBLIGATORIA", "Indica il motivo del blocco (es. 'Allenamento Pulcini').")
    rules.check_internal_interval(starts_at, ends_at, now)
    with tx() as cur:
        court = _court(cur, court_id, lock=True)
        if _overlapping(cur, court_id, starts_at, ends_at):
            raise Conflict("SLOT_OCCUPATO", "L'intervallo si sovrappone a prenotazioni esistenti su questo campo.")
        booking = _insert(
            cur, court_id=court_id, kind="interna", user_id=None, label=label.strip(), starts_at=starts_at,
            ends_at=ends_at, status="interna", price_cents=0, created_by=actor_id, created_at=now, admin_note=None,
        )
        audit.log(cur, actor_id, "blocco_interno", "bookings", booking["id"], {"label": label})
        return _decorate(booking, court)


ALLOWED = {
    # stato attuale → stati raggiungibili
    "da_pagare": {"pagata", "no_show", "cancellata"},
    "pagata": {"da_pagare", "cancellata"},     # correzione di un errore di registrazione
    "no_show": set(),                         # si chiude dalla penalità (saldata / giustificata)
    "interna": {"cancellata"},
    "cancellata": set(),
}


def set_status(*, booking_id: int, new_status: str, actor_id: int, note: str | None = None) -> dict:
    now = clock.now()
    with tx() as cur:
        b = cur.execute("SELECT * FROM bookings WHERE id = %s", (booking_id,)).fetchone()
        if not b:
            raise NotFound("PRENOTAZIONE_INESISTENTE", "Prenotazione non trovata.")
        if b["user_id"]:
            cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (b["user_id"],))
        b = cur.execute("SELECT * FROM bookings WHERE id = %s FOR UPDATE", (booking_id,)).fetchone()
        if new_status not in ALLOWED.get(b["status"], set()):
            raise Conflict("TRANSIZIONE_NON_VALIDA",
                           f"Non si può passare da '{b['status']}' a '{new_status}'.")
        if new_status == "no_show" and b["starts_at"] > now:
            raise Conflict("NO_SHOW_PREMATURO", "Il no-show si registra solo dopo l'orario di inizio.")
        cur.execute(
            """UPDATE bookings SET status = %s, status_changed_at = %s, status_changed_by = %s,
                      admin_note = coalesce(%s, admin_note) WHERE id = %s""",
            (new_status, now, actor_id, note, booking_id),
        )
        result = {"booking_id": booking_id, "status": new_status}
        if new_status == "no_show":
            penalties.create_for_booking(cur, b, actor_id)
            result["standing"] = penalties.standing(cur, b["user_id"])
        audit.log(cur, actor_id, f"stato_{new_status}", "bookings", booking_id, {"da": b["status"]})
        return result


def _decorate(b: dict, court: dict | None = None) -> dict:
    out = {
        "id": b["id"],
        "court_id": b["court_id"],
        "kind": b["kind"],
        "status": b["status"],
        "starts_at": b["starts_at"].isoformat(timespec="minutes"),
        "ends_at": b["ends_at"].isoformat(timespec="minutes"),
        "price_cents": b["price_cents"],
        "label": b.get("label"),
    }
    if court:
        out.update(court_name=court["court_name"], court_slug=court["slug"], sport=court["code"])
    return out


# ------------------------------------------------------------------ letture
def user_bookings(cur, user_id: int) -> list[dict]:
    rows = cur.execute(
        """SELECT b.*, c.name AS court_name, c.slug, c.sport_code AS code
           FROM bookings b JOIN courts c ON c.id = b.court_id
           WHERE b.user_id = %s ORDER BY b.starts_at DESC""",
        (user_id,),
    ).fetchall()
    return [_decorate(r, r) for r in rows]


def sports_catalog(cur) -> list[dict]:
    sports = cur.execute("SELECT * FROM sports ORDER BY sort_order").fetchall()
    courts = cur.execute("SELECT * FROM courts ORDER BY sort_order").fetchall()
    return [
        {
            "code": s["code"], "name": s["name"], "duration_min": s["duration_min"],
            "last_start": s["last_start"].strftime("%H:%M"), "price_cents": s["price_cents"],
            "courts": [{"id": c["id"], "slug": c["slug"], "name": c["name"]}
                       for c in courts if c["sport_code"] == s["code"]],
        }
        for s in sports
    ]


def board(cur, day: date) -> dict:
    """Bacheca pubblica: occupazione dei campi. Nessun dato personale (solo 'Occupato' o etichetta attività interna)."""
    courts = cur.execute(
        "SELECT c.*, s.name AS sport_name FROM courts c JOIN sports s ON s.code = c.sport_code ORDER BY c.sort_order"
    ).fetchall()
    rows = cur.execute(
        """SELECT court_id, kind, label, starts_at, ends_at FROM bookings
           WHERE status <> 'cancellata' AND starts_at >= %s AND starts_at < %s ORDER BY starts_at""",
        (datetime.combine(day, rules.OPENING), datetime.combine(day + timedelta(days=1), rules.OPENING.replace(hour=0))),
    ).fetchall()
    return {
        "date": day.isoformat(),
        "opening": "09:00",
        "closing": "23:00",
        "courts": [
            {
                "id": c["id"], "slug": c["slug"], "name": c["name"], "sport": c["sport_code"],
                "sport_name": c["sport_name"],
                "busy": [
                    {"start": r["starts_at"].strftime("%H:%M"), "end": r["ends_at"].strftime("%H:%M"),
                     "kind": r["kind"], "label": r["label"] if r["kind"] == "interna" else "Occupato"}
                    for r in rows if r["court_id"] == c["id"]
                ],
            }
            for c in courts
        ],
    }


def slots(cur, slug: str, day: date) -> dict:
    """Tutti gli orari di inizio validi per il campo, con lo stato di ciascuno.

    L'interfaccia mostra solo questi: orari fuori scaglione o oltre il limite dello sport non sono selezionabili.
    """
    court = court_by_slug(cur, slug)
    sport = sport_rule(court)
    now = clock.now()
    last_day = now.date() + timedelta(days=settings.booking_window_days)
    busy = cur.execute(
        """SELECT starts_at, ends_at FROM bookings
           WHERE court_id = %s AND status <> 'cancellata' AND starts_at::date = %s""",
        (court["court_id"], day),
    ).fetchall()
    out = []
    for start in rules.candidate_starts(sport, day):
        end = rules.end_for(sport, start)
        if start <= now:
            state = "passato"
        elif day > last_day:
            state = "oltre_finestra"
        elif any(b["starts_at"] <= start < b["ends_at"] for b in busy):
            state = "occupato"
        elif any(b["starts_at"] < end and start < b["ends_at"] for b in busy):
            state = "sovrapposto"   # l'inizio è libero ma la durata invade una prenotazione successiva
        else:
            state = "libero"
        out.append({"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M"), "state": state})
    return {
        "court": {"id": court["court_id"], "slug": court["slug"], "name": court["court_name"]},
        "sport": {"code": sport.code, "name": sport.name, "duration_min": sport.duration_min,
                  "last_start": sport.last_start.strftime("%H:%M"), "price_cents": sport.price_cents},
        "date": day.isoformat(),
        "window_last_day": last_day.isoformat(),
        "slots": out,
    }
