"""Area amministratore (presidente, Beppi al banchetto, ...)."""
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, EmailStr, Field

from .. import clock
from ..db import tx
from ..errors import DomainError, NotFound
from ..services import bookings, members, penalties
from .deps import require_admin

router = APIRouter(prefix="/api/admin", tags=["amministratore"])


class MemberIn(BaseModel):
    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    email: EmailStr
    phone: str | None = None


class AdminBookingIn(BaseModel):
    type: Literal["socio", "interna"]
    court_id: int
    date: date
    start: time
    end: time | None = Field(None, description="Solo per blocchi interni")
    user_id: int | None = Field(None, description="Solo per prenotazioni per conto di un socio")
    label: str | None = Field(None, description="Solo per blocchi interni, es. 'Allenamento Pulcini'")


class StatusIn(BaseModel):
    status: Literal["pagata", "no_show", "cancellata", "da_pagare"]
    note: str | None = None


class ResolveIn(BaseModel):
    action: Literal["saldata", "giustificata"]
    note: str | None = None


def _base(request: Request) -> str:
    return str(request.base_url)


def _member_row(cur, u: dict, today: date) -> dict:
    card = members.current_card(cur, u["id"])
    return {
        "id": u["id"], "first_name": u["first_name"], "last_name": u["last_name"], "email": u["email"],
        "phone": u["phone"], "activated": u["activated_at"] is not None,
        "card": members.card_info(card, today), "standing": penalties.standing(cur, u["id"]),
        "active_bookings": bookings.active_future_count(cur, u["id"], clock.now()),
    }


@router.get("/members", summary="Elenco/ricerca soci")
def list_members(q: str | None = None, _: dict = Depends(require_admin)):
    with tx() as cur:
        like = f"%{q.strip()}%" if q else "%"
        rows = cur.execute(
            """SELECT u.* FROM users u LEFT JOIN memberships m ON m.user_id = u.id AND m.superseded_at IS NULL
               WHERE u.role = 'socio' AND (u.first_name ILIKE %s OR u.last_name ILIKE %s OR u.email ILIKE %s
                     OR to_char(m.card_number, 'FM00000') LIKE %s)
               ORDER BY u.last_name, u.first_name""",
            (like, like, like, like),
        ).fetchall()
        today = clock.today()
        return [_member_row(cur, u, today) for u in rows]


@router.post("/members", status_code=201, summary="Nuovo socio + tessera + link di attivazione monouso")
def create_member(body: MemberIn, request: Request, admin: dict = Depends(require_admin)):
    with tx() as cur:
        r = members.create_member(cur, first_name=body.first_name, last_name=body.last_name,
                                  email=body.email, phone=body.phone, actor_id=admin["id"])
        out = _member_row(cur, r["user"], clock.today())
    out["activation_url"] = members.activation_url(r["token"], _base(request))
    return out


@router.post("/admins", status_code=201, summary="Nuovo amministratore + link di attivazione")
def create_admin(body: MemberIn, request: Request, admin: dict = Depends(require_admin)):
    with tx() as cur:
        r = members.create_member(cur, first_name=body.first_name, last_name=body.last_name,
                                  email=body.email, phone=body.phone, actor_id=admin["id"], role="admin")
    return {"id": r["user"]["id"], "activation_url": members.activation_url(r["token"], _base(request))}


@router.get("/members/{user_id}", summary="Scheda socio: tessera, penalità, prenotazioni")
def member_detail(user_id: int, _: dict = Depends(require_admin)):
    with tx() as cur:
        u = cur.execute("SELECT * FROM users WHERE id = %s AND role = 'socio'", (user_id,)).fetchone()
        if not u:
            raise NotFound("SOCIO_INESISTENTE", "Socio non trovato.")
        out = _member_row(cur, u, clock.today())
        out["bookings"] = bookings.user_bookings(cur, user_id)
        out["penalties"] = [
            {**p, "created_at": p["created_at"].isoformat(timespec="minutes"),
             "resolved_at": p["resolved_at"] and p["resolved_at"].isoformat(timespec="minutes")}
            for p in cur.execute(
                "SELECT id, booking_id, status, amount_cents, created_at, resolved_at, note FROM penalties "
                "WHERE user_id = %s ORDER BY created_at DESC", (user_id,)).fetchall()
        ]
        out["cards"] = [
            {"card_number": c["card_number"], "issued_on": c["issued_on"].isoformat(),
             "expires_on": c["expires_on"].isoformat(), "current": c["superseded_at"] is None}
            for c in cur.execute("SELECT * FROM memberships WHERE user_id = %s ORDER BY id DESC",
                                 (user_id,)).fetchall()
        ]
        return out


@router.post("/members/{user_id}/renew", summary="Rinnovo tessera (ultimo mese): +1 anno dalla scadenza")
def renew(user_id: int, admin: dict = Depends(require_admin)):
    with tx() as cur:
        members.renew(cur, user_id, admin["id"])
        u = cur.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        return _member_row(cur, u, clock.today())


@router.post("/members/{user_id}/new-card", summary="Tessera scaduta: nuova tessera con nuovo numero")
def new_card(user_id: int, admin: dict = Depends(require_admin)):
    with tx() as cur:
        members.issue_new_card(cur, user_id, admin["id"])
        u = cur.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        return _member_row(cur, u, clock.today())


@router.post("/members/{user_id}/link", summary="Genera un nuovo link monouso (attivazione o reset password)")
def new_link(user_id: int, request: Request, admin: dict = Depends(require_admin)):
    with tx() as cur:
        token, purpose = members.new_link(cur, user_id, admin["id"])
    return {"purpose": purpose, "activation_url": members.activation_url(token, _base(request))}


@router.get("/bookings", summary="Prenotazioni di un giorno con i nomi dei soci")
def list_bookings(day: date = Query(None, alias="date"), status: str | None = None,
                  _: dict = Depends(require_admin)):
    day = day or clock.today()
    with tx() as cur:
        rows = cur.execute(
            """SELECT b.*, c.name AS court_name, c.slug, c.sport_code AS code,
                      u.first_name, u.last_name, m.card_number,
                      p.id AS penalty_id, p.status AS penalty_status
               FROM bookings b JOIN courts c ON c.id = b.court_id
               LEFT JOIN users u ON u.id = b.user_id
               LEFT JOIN memberships m ON m.user_id = u.id AND m.superseded_at IS NULL
               LEFT JOIN penalties p ON p.booking_id = b.id
               WHERE b.starts_at::date = %s AND (%s::text IS NULL OR b.status::text = %s)
               ORDER BY c.sort_order, b.starts_at""",
            (day, status, status),
        ).fetchall()
        out = []
        for r in rows:
            d = bookings._decorate(r, r)
            d.update(
                member=(f"{r['first_name']} {r['last_name']}" if r["user_id"] else None),
                user_id=r["user_id"],
                card_number=r["card_number"],
                penalty_id=r["penalty_id"], penalty_status=r["penalty_status"],
                admin_note=r["admin_note"],
                started=r["starts_at"] <= clock.now(),
            )
            out.append(d)
        return out


@router.post("/bookings", status_code=201, summary="Prenotazione per conto di un socio o blocco per attività interna")
def admin_book(body: AdminBookingIn, admin: dict = Depends(require_admin)):
    start = datetime.combine(body.date, body.start)
    if body.type == "socio":
        if not body.user_id:
            raise DomainError("SOCIO_OBBLIGATORIO", "Seleziona il socio per cui prenotare.")
        return bookings.create_member_booking(user_id=body.user_id, court_id=body.court_id,
                                              starts_at=start, actor_id=admin["id"])
    if not body.end:
        raise DomainError("FINE_OBBLIGATORIA", "Indica l'orario di fine del blocco.")
    return bookings.create_internal_block(court_id=body.court_id, starts_at=start,
                                          ends_at=datetime.combine(body.date, body.end),
                                          label=body.label or "", actor_id=admin["id"])


@router.post("/bookings/{booking_id}/status", summary="Registra pagata / no-show / cancellata")
def set_status(booking_id: int, body: StatusIn, admin: dict = Depends(require_admin)):
    return bookings.set_status(booking_id=booking_id, new_status=body.status, actor_id=admin["id"], note=body.note)


@router.get("/penalties", summary="Penalità (default: solo aperte)")
def list_penalties(status: str = "aperta", _: dict = Depends(require_admin)):
    status = None if status in ("", "tutte") else status
    with tx() as cur:
        rows = cur.execute(
            """SELECT p.*, u.first_name, u.last_name, b.starts_at, c.name AS court_name
               FROM penalties p JOIN users u ON u.id = p.user_id
               JOIN bookings b ON b.id = p.booking_id JOIN courts c ON c.id = b.court_id
               WHERE (%s::text IS NULL OR p.status::text = %s) ORDER BY p.created_at DESC""",
            (status, status),
        ).fetchall()
        return [
            {"id": r["id"], "user_id": r["user_id"], "member": f"{r['first_name']} {r['last_name']}",
             "booking_id": r["booking_id"], "court_name": r["court_name"],
             "booking_starts_at": r["starts_at"].isoformat(timespec="minutes"), "status": r["status"],
             "amount_cents": r["amount_cents"], "standing": penalties.standing(cur, r["user_id"])}
            for r in rows
        ]


@router.post("/penalties/{penalty_id}/resolve", summary="Chiude una penalità: saldata o giustificata")
def resolve_penalty(penalty_id: int, body: ResolveIn, admin: dict = Depends(require_admin)):
    with tx() as cur:
        return penalties.resolve(cur, penalty_id, body.action, admin["id"], body.note)
