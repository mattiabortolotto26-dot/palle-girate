"""Regola critica: due o più persone che prenotano lo stesso campo nello stesso istante.

I thread partono insieme grazie a una Barrier e usano connessioni distinte al database,
esattamente come richieste HTTP parallele servite da worker diversi.
"""
import threading
from datetime import timedelta

import psycopg
import pytest

from app import db
from app.config import settings
from app.errors import DomainError
from app.services import bookings
from tests.conftest import COURT, NOW, at

N = 25


def run_parallel(calls):
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def worker(i, fn):
        barrier.wait()
        try:
            results[i] = ("ok", fn())
        except DomainError as e:
            results[i] = ("err", e.code)
        except Exception as e:  # noqa: BLE001 - qualsiasi altro errore fa fallire il test
            results[i] = ("crash", repr(e))

    threads = [threading.Thread(target=worker, args=(i, fn)) for i, fn in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return results


def rows_on(court):
    with db.tx() as cur:
        return cur.execute("SELECT starts_at, ends_at FROM bookings WHERE court_id=%s AND status<>'cancellata' "
                           "ORDER BY starts_at", (COURT[court],)).fetchall()


@pytest.mark.parametrize("repeat", range(3))
def test_same_slot_same_moment_only_one_wins(make_member, repeat):
    users = [make_member() for _ in range(N)]
    start = at(2, "18:00")
    results = run_parallel([
        (lambda u=u: bookings.create_member_booking(user_id=u, court_id=COURT["calcio"], starts_at=start, actor_id=u))
        for u in users
    ])
    ok = [r for r in results if r[0] == "ok"]
    errs = [r for r in results if r[0] == "err"]
    assert len(ok) == 1, results
    assert len(errs) == N - 1 and {e[1] for e in errs} == {"SLOT_OCCUPATO"}
    assert len(rows_on("calcio")) == 1


def test_overlapping_starts_never_produce_overlaps(make_member):
    """25 soci tentano il calcio con inizi diversi (09:00, 09:15, ...): nessuna sovrapposizione nel DB."""
    users = [make_member() for _ in range(N)]
    starts = [at(3, "09:00") + timedelta(minutes=15 * i) for i in range(N)]
    results = run_parallel([
        (lambda u=u, s=s: bookings.create_member_booking(user_id=u, court_id=COURT["calcio"], starts_at=s, actor_id=u))
        for u, s in zip(users, starts)
    ])
    assert not [r for r in results if r[0] == "crash"], results
    rows = rows_on("calcio")
    assert len(rows) >= 1
    for a, b in zip(rows, rows[1:]):
        assert a["ends_at"] <= b["starts_at"], "sovrapposizione trovata!"


def test_same_member_parallel_requests_respect_limit_of_3(make_member):
    u = make_member()
    targets = [("calcio", "10:00"), ("tennis-1", "10:00"), ("tennis-2", "10:00"),
               ("basket", "10:00"), ("bocce", "10:00"), ("bocce", "12:00"), ("basket", "12:00")]
    results = run_parallel([
        (lambda c=c, h=h: bookings.create_member_booking(user_id=u, court_id=COURT[c], starts_at=at(1, h), actor_id=u))
        for c, h in targets
    ])
    ok = [r for r in results if r[0] == "ok"]
    assert len(ok) == settings.max_active_bookings, results
    assert {r[1] for r in results if r[0] == "err"} == {"LIMITE_PRENOTAZIONI"}


def test_member_and_admin_block_race(make_member, admin_id):
    """Il socio da casa e Beppi al banchetto (blocco Pulcini) sullo stesso campo nello stesso istante."""
    u = make_member()
    results = run_parallel([
        lambda: bookings.create_member_booking(user_id=u, court_id=COURT["calcio"], starts_at=at(1, "15:00"), actor_id=u),
        lambda: bookings.create_internal_block(court_id=COURT["calcio"], starts_at=at(1, "14:00"),
                                               ends_at=at(1, "18:00"), label="Pulcini", actor_id=admin_id),
    ])
    assert sorted(r[0] for r in results) == ["err", "ok"], results
    assert len(rows_on("calcio")) == 1


def test_database_exclusion_constraint_is_last_line_of_defence(make_member):
    """Anche saltando i lock applicativi, PostgreSQL rifiuta la seconda riga sovrapposta."""
    u1, u2 = make_member(), make_member()
    s, e = at(1, "18:00"), at(1, "19:30")
    sql = ("INSERT INTO bookings (court_id, kind, user_id, starts_at, ends_at, status, price_cents, created_by, created_at) "
           "VALUES (%s,'socio',%s,%s,%s,'da_pagare',6000,%s,%s)")
    with psycopg.connect(settings.database_url) as c1, psycopg.connect(settings.database_url) as c2:
        c1.execute(sql, (COURT["calcio"], u1, s, e, u1, NOW))       # transazione 1 aperta, non ancora committata
        outcome = {}

        def second():
            try:
                c2.execute(sql, (COURT["calcio"], u2, s + timedelta(minutes=30), e + timedelta(minutes=30), u2, NOW))
                c2.commit()
                outcome["r"] = "ok"
            except psycopg.errors.ExclusionViolation:
                c2.rollback()
                outcome["r"] = "exclusion_violation"

        t = threading.Thread(target=second)
        t.start()                    # la seconda insert resta in attesa sul vincolo...
        t.join(1)
        c1.commit()                  # ...finché la prima non fa commit
        t.join(10)
    assert outcome["r"] == "exclusion_violation"
    assert len(rows_on("calcio")) == 1
