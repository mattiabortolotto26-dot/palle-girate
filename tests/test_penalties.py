"""Ammonizione → cartellino rosso → prenotazioni future mantenute → sblocco."""
import pytest

from app import clock, db
from app.errors import DomainError
from app.services import bookings, notices, penalties
from tests.conftest import COURT, at


def book(uid, court, start):
    return bookings.create_member_booking(user_id=uid, court_id=COURT[court], starts_at=start, actor_id=uid)


def standing(uid):
    with db.tx() as cur:
        return penalties.standing(cur, uid)


def notice_keys(uid):
    with db.tx() as cur:
        user = cur.execute("SELECT * FROM users WHERE id=%s", (uid,)).fetchone()
        return {n["key"]: n for n in notices.for_user(cur, user)}


def test_full_penalty_flow(make_member, admin_id):
    u = make_member()
    b1 = book(u, "bocce", at(1, "10:00"))
    b2 = book(u, "bocce", at(2, "10:00"))
    b3 = book(u, "tennis-1", at(5, "18:00"))

    # giorno 1: non si presenta → 1ª penalità = AMMONIZIONE
    clock.set_now(at(1, "12:00"))
    r = bookings.set_status(booking_id=b1["id"], new_status="no_show", actor_id=admin_id)
    assert r["standing"]["level"] == "ammonizione" and r["standing"]["can_book"]
    assert "ammonizione" in notice_keys(u) and notice_keys(u)["ammonizione"]["modal"]
    b4 = book(u, "basket", at(6, "18:00"))  # con l'ammonizione può ancora prenotare

    # giorno 2: seconda assenza → CARTELLINO ROSSO
    clock.set_now(at(2, "12:00"))
    r = bookings.set_status(booking_id=b2["id"], new_status="no_show", actor_id=admin_id)
    assert r["standing"] == {"level": "cartellino_rosso", "strikes": 2, "open": 2, "can_book": False}
    assert "cartellino_rosso" in notice_keys(u)
    with pytest.raises(DomainError) as e:
        book(u, "calcio", at(7, "18:00"))
    assert e.value.code == "CARTELLINO_ROSSO"

    # le prenotazioni future già fatte RESTANO attive
    with db.tx() as cur:
        st = {r["id"]: r["status"] for r in cur.execute("SELECT id, status FROM bookings WHERE user_id=%s", (u,))}
    assert st[b3["id"]] == "da_pagare" and st[b4["id"]] == "da_pagare"

    # salda una sola delle due: resta rosso (2 penalità valide, 1 ancora aperta)
    with db.tx() as cur:
        pids = [r["id"] for r in cur.execute("SELECT id FROM penalties WHERE user_id=%s ORDER BY id", (u,))]
        assert penalties.resolve(cur, pids[0], "saldata", admin_id)["level"] == "cartellino_rosso"
        # salda anche l'altra: sbloccato (resta lo storico come ammonizione)
        s = penalties.resolve(cur, pids[1], "saldata", admin_id)
    assert s == {"level": "ammonizione", "strikes": 2, "open": 0, "can_book": True}
    assert book(u, "calcio", at(7, "18:00"))

    # un'ulteriore assenza dopo il rosso → di nuovo rosso subito
    clock.set_now(at(5, "19:30"))
    r = bookings.set_status(booking_id=b3["id"], new_status="no_show", actor_id=admin_id)
    assert r["standing"]["level"] == "cartellino_rosso"


def test_justified_exception_removes_penalty(make_member, admin_id):
    u = make_member()
    b1 = book(u, "bocce", at(1, "10:00"))
    b2 = book(u, "bocce", at(2, "10:00"))
    clock.set_now(at(2, "12:00"))
    bookings.set_status(booking_id=b1["id"], new_status="no_show", actor_id=admin_id)
    bookings.set_status(booking_id=b2["id"], new_status="no_show", actor_id=admin_id)
    assert not standing(u)["can_book"]
    with db.tx() as cur:
        pid = cur.execute("SELECT id FROM penalties WHERE booking_id=%s", (b2["id"],)).fetchone()["id"]
        s = penalties.resolve(cur, pid, "giustificata", admin_id, "Ricoverato in ospedale")
    assert s == {"level": "ammonizione", "strikes": 1, "open": 1, "can_book": True}


def test_no_show_only_after_start(make_member, admin_id):
    u = make_member()
    b = book(u, "bocce", at(1, "10:00"))
    with pytest.raises(DomainError) as e:
        bookings.set_status(booking_id=b["id"], new_status="no_show", actor_id=admin_id)
    assert e.value.code == "NO_SHOW_PREMATURO"


def test_paid_and_invalid_transitions(make_member, admin_id):
    u = make_member()
    b = book(u, "bocce", at(1, "10:00"))
    assert bookings.set_status(booking_id=b["id"], new_status="pagata", actor_id=admin_id)["status"] == "pagata"
    with pytest.raises(DomainError):
        bookings.set_status(booking_id=b["id"], new_status="no_show", actor_id=admin_id)  # pagata ⇒ si è presentato
    assert standing(u)["level"] == "nessuna"


def test_cancel_on_phone_request_has_no_penalty(make_member, admin_id):
    u = make_member()
    b = book(u, "calcio", at(1, "10:00"))
    bookings.set_status(booking_id=b["id"], new_status="cancellata", actor_id=admin_id, note="Telefonata del socio")
    assert standing(u) == {"level": "nessuna", "strikes": 0, "open": 0, "can_book": True}
