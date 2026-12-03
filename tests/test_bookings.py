"""Regole di prenotazione verificate end-to-end sul database."""
from datetime import datetime, timedelta

import psycopg
import pytest

from app import clock, db
from app.errors import DomainError
from app.services import bookings, members
from tests.conftest import COURT, NOW, at


def book(uid, court, start):
    return bookings.create_member_booking(user_id=uid, court_id=COURT[court], starts_at=start, actor_id=uid)


def err(fn, *a, **k):
    with pytest.raises(DomainError) as e:
        fn(*a, **k)
    return e.value.code


# --------------------------------------------------------------- scaglioni e orari limite
def test_15_minute_grid(make_member):
    u = make_member()
    assert err(book, u, "tennis-1", at(1, "10:07")) == "SLOT_NON_VALIDO"
    b = book(u, "tennis-1", at(1, "10:15"))
    assert b["starts_at"].endswith("10:15") and b["ends_at"].endswith("11:15")


def test_calcio_2130_limit_vs_others_2200(make_member):
    u1, u2 = make_member(), make_member()
    assert book(u1, "calcio", at(1, "21:30"))["ends_at"].endswith("23:00")
    assert err(book, u1, "calcio", at(2, "21:45")) == "OLTRE_ORARIO_LIMITE"
    assert err(book, u1, "calcio", at(2, "22:00")) == "OLTRE_ORARIO_LIMITE"
    assert book(u1, "tennis-1", at(1, "22:00"))["ends_at"].endswith("23:00")
    assert book(u1, "basket", at(1, "22:00"))["ends_at"].endswith("23:00")
    assert book(u2, "bocce", at(1, "22:00"))["ends_at"].endswith("23:00")
    assert book(u2, "tennis-2", at(1, "21:45"))["ends_at"].endswith("22:45")
    assert err(book, u2, "tennis-2", at(2, "22:15")) == "OLTRE_ORARIO_LIMITE"
    assert err(book, u2, "bocce", at(2, "23:00")) == "OLTRE_ORARIO_LIMITE"
    assert err(book, u2, "bocce", at(2, "08:45")) == "FUORI_ORARIO"


def test_durations_are_fixed(make_member):
    u = make_member()
    assert book(u, "calcio", at(1, "10:00"))["ends_at"].endswith("11:30")
    assert book(u, "bocce", at(1, "09:15"))["ends_at"].endswith("10:15")


def test_database_rejects_invalid_rows_even_bypassing_the_app(admin_id, make_member):
    """Difesa in profondità: CHECK e trigger rifiutano righe scritte direttamente in SQL."""
    u = make_member()
    bad = [
        (COURT["calcio"], at(1, "22:00"), at(1, "23:30")),    # oltre chiusura
        (COURT["calcio"], at(1, "21:45"), at(1, "23:15")),    # oltre chiusura
        (COURT["calcio"], at(1, "10:00"), at(1, "11:00")),    # durata calcio sbagliata
        (COURT["tennis-1"], at(1, "10:07"), at(1, "11:07")),  # fuori scaglione
        (COURT["tennis-1"], at(1, "08:00"), at(1, "09:00")),  # prima dell'apertura
    ]
    for court, s, e in bad:
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
            with db.tx() as cur:
                cur.execute(
                    "INSERT INTO bookings (court_id, kind, user_id, starts_at, ends_at, status, created_by, created_at) "
                    "VALUES (%s,'socio',%s,%s,%s,'da_pagare',%s,%s)", (court, u, s, e, u, NOW))


# --------------------------------------------------------------- finestra 14 giorni
def test_14_day_window(make_member):
    u = make_member()
    assert book(u, "tennis-1", at(14, "22:00"))
    assert err(book, u, "tennis-1", at(15, "09:00")) == "OLTRE_FINESTRA"
    assert err(book, u, "tennis-1", at(0, "09:00")) == "NEL_PASSATO"
    assert book(u, "tennis-1", at(0, "10:15"))  # oggi, più tardi: ok


# --------------------------------------------------------------- tessera valida alla data prenotata
def test_card_must_be_valid_on_booking_day(make_member, admin_id):
    # tessera rilasciata un anno fa meno 7 giorni → scade (primo giorno non valido) tra 7 giorni
    issued = NOW.date() - timedelta(days=365 - 7)
    u = make_member(issued_on=issued)
    with db.tx() as cur:
        exp = members.current_card(cur, u)["expires_on"]
    assert exp == NOW.date() + timedelta(days=7)
    assert book(u, "tennis-1", at(6, "10:00"))                        # ultimo giorno valido
    assert err(book, u, "tennis-1", at(7, "10:00")) == "TESSERA_NON_VALIDA_ALLA_DATA"
    assert err(book, u, "tennis-1", at(10, "10:00")) == "TESSERA_NON_VALIDA_ALLA_DATA"
    with db.tx() as cur:
        members.renew(cur, u, admin_id)
    assert book(u, "tennis-1", at(10, "10:00"))


def test_expired_card_cannot_book(make_member):
    u = make_member(issued_on=NOW.date() - timedelta(days=400))
    assert err(book, u, "bocce", at(1, "10:00")) == "TESSERA_NON_VALIDA_ALLA_DATA"


# --------------------------------------------------------------- massimo 3 prenotazioni future attive
def test_max_three_active_future_bookings(make_member, admin_id):
    u = make_member()
    b1 = book(u, "calcio", at(1, "10:00"))
    book(u, "tennis-1", at(1, "10:00"))
    book(u, "tennis-2", at(1, "10:00"))  # anche due campi da tennis insieme: consentito
    assert err(book, u, "bocce", at(2, "10:00")) == "LIMITE_PRENOTAZIONI"
    bookings.set_status(booking_id=b1["id"], new_status="cancellata", actor_id=admin_id)
    assert book(u, "bocce", at(2, "10:00"))
    assert err(book, u, "basket", at(3, "10:00")) == "LIMITE_PRENOTAZIONI"
    # quando una prenotazione è iniziata non conta più come "futura attiva"
    clock.set_now(at(1, "10:01"))
    assert book(u, "basket", at(3, "10:00"))


# --------------------------------------------------------------- sovrapposizioni
def test_overlaps_full_and_partial(make_member):
    a, b = make_member(), make_member()
    book(a, "calcio", at(1, "10:00"))                 # 10:00–11:30
    assert err(book, b, "calcio", at(1, "10:00")) == "SLOT_OCCUPATO"
    assert err(book, b, "calcio", at(1, "11:15")) == "SLOT_OCCUPATO"   # parziale in coda
    assert err(book, b, "calcio", at(1, "09:00")) == "SLOT_OCCUPATO"   # 09:00–10:30 parziale in testa
    assert book(b, "calcio", at(1, "11:30"))          # adiacente: ok
    assert book(b, "tennis-1", at(1, "10:00"))        # altro campo: ok


def test_cancelled_slot_is_free_again(make_member, admin_id):
    a, b = make_member(), make_member()
    x = book(a, "bocce", at(1, "18:00"))
    bookings.set_status(booking_id=x["id"], new_status="cancellata", actor_id=admin_id)
    assert book(b, "bocce", at(1, "18:00"))


# --------------------------------------------------------------- blocchi interni dell'admin
def test_internal_block_by_admin(make_member, admin_id):
    blk = bookings.create_internal_block(court_id=COURT["calcio"], starts_at=at(1, "14:00"),
                                         ends_at=at(1, "18:00"), label="Allenamento Pulcini", actor_id=admin_id)
    assert blk["status"] == "interna"
    u = make_member()
    assert err(book, u, "calcio", at(1, "15:00")) == "SLOT_OCCUPATO"
    assert err(book, u, "calcio", at(1, "13:00")) == "SLOT_OCCUPATO"   # 13:00–14:30 invade il blocco
    assert book(u, "calcio", at(1, "18:00"))
    with pytest.raises(DomainError):
        bookings.create_internal_block(court_id=COURT["calcio"], starts_at=at(2, "14:10"),
                                       ends_at=at(2, "18:00"), label="x", actor_id=admin_id)
    # oltre i 14 giorni l'admin può bloccare (es. calendario campionato)
    assert bookings.create_internal_block(court_id=COURT["calcio"], starts_at=at(30, "15:00"),
                                          ends_at=at(30, "17:00"), label="Campionato", actor_id=admin_id)


def test_admin_books_on_behalf_with_member_rules(make_member, admin_id):
    u = make_member()
    b = bookings.create_member_booking(user_id=u, court_id=COURT["bocce"], starts_at=at(1, "09:00"), actor_id=admin_id)
    assert b["status"] == "da_pagare"
    with db.tx() as cur:
        assert cur.execute("SELECT created_by FROM bookings WHERE id=%s", (b["id"],)).fetchone()["created_by"] == admin_id


# --------------------------------------------------------------- bacheca pubblica
def test_public_board_has_no_personal_data(make_member, admin_id):
    u = make_member()
    book(u, "tennis-1", at(1, "18:00"))
    bookings.create_internal_block(court_id=COURT["calcio"], starts_at=at(1, "14:00"),
                                   ends_at=at(1, "18:00"), label="Allenamento Pulcini", actor_id=admin_id)
    with db.tx() as cur:
        bd = bookings.board(cur, at(1, "00:00").date())
    flat = str(bd)
    assert "Socio" not in flat and "@" not in flat
    t1 = next(c for c in bd["courts"] if c["slug"] == "tennis-1")
    assert t1["busy"] == [{"start": "18:00", "end": "19:00", "kind": "socio", "label": "Occupato"}]
    assert len(bd["courts"]) == 5


def test_slots_states(make_member):
    u = make_member()
    book(u, "calcio", at(1, "12:00"))  # 12:00–13:30
    with db.tx() as cur:
        s = {x["start"]: x["state"] for x in bookings.slots(cur, "calcio", at(1, "00:00").date())["slots"]}
    assert s["10:30"] == "libero"       # 10:30–12:00 adiacente
    assert s["10:45"] == "sovrapposto"  # 10:45–12:15 invade
    assert s["12:00"] == "occupato"
    assert s["13:30"] == "libero"
    assert "21:30" in s and "21:45" not in s and "22:00" not in s
    with db.tx() as cur:
        t = bookings.slots(cur, "tennis-1", NOW.date())["slots"]
    assert t[0]["start"] == "09:00" and t[0]["state"] == "passato"
    assert t[-1]["start"] == "22:00"
    with db.tx() as cur:
        far = bookings.slots(cur, "tennis-1", at(20, "00:00").date())["slots"]
    assert {x["state"] for x in far} == {"oltre_finestra"}


def test_price_is_frozen_on_booking(make_member):
    u = make_member()
    b = book(u, "calcio", at(1, "10:00"))
    with db.tx() as cur:
        cur.execute("UPDATE sports SET price_cents = 7000 WHERE code = 'calcio'")
        assert cur.execute("SELECT price_cents FROM bookings WHERE id=%s", (b["id"],)).fetchone()["price_cents"] == 6000
    assert isinstance(datetime.fromisoformat(b["starts_at"]), datetime)
