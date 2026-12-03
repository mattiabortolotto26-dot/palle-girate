"""Fixture comuni. I test girano su un PostgreSQL REALE (serve per i lock e il vincolo EXCLUDE).

DB di test: variabile TEST_DATABASE_URL (default: pallegirate_test su localhost). Lo schema viene
ricreato da zero prima di ogni test.
"""
import os
from datetime import datetime, time, timedelta

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://pallegirate:pallegirate@localhost:5432/pallegirate_test"
)

import pytest  # noqa: E402

from app import clock, db, security  # noqa: E402
from app.services import members  # noqa: E402

# "Oggi" nei test: giovedì 3 dicembre 2026, ore 10:00
NOW = datetime(2026, 12, 3, 10, 0)
COURT = {"calcio": 1, "tennis-1": 2, "tennis-2": 3, "basket": 4, "bocce": 5}
PASSWORD = "Password123"


def at(days: int, hhmm: str) -> datetime:
    return datetime.combine(NOW.date() + timedelta(days=days), time.fromisoformat(hhmm))


@pytest.fixture(autouse=True)
def fresh_db():
    db.close_pool()
    db.reset_schema()
    db.init_pool(max_size=40)
    clock.set_now(NOW)
    yield
    clock.set_now(None)
    db.close_pool()


def _activate(cur, user_id):
    cur.execute("UPDATE users SET password_hash = %s, activated_at = %s WHERE id = %s",
                (security.hash_password(PASSWORD), clock.now(), user_id))


@pytest.fixture
def admin_id():
    with db.tx() as cur:
        r = members.create_member(cur, first_name="Beppi", last_name="Admin", email="admin@test.it",
                                  phone=None, actor_id=None, role="admin")
        _activate(cur, r["user"]["id"])
        return r["user"]["id"]


@pytest.fixture
def make_member(admin_id):
    counter = {"n": 0}

    def factory(issued_on=None, active=True, email=None):
        counter["n"] += 1
        with db.tx() as cur:
            r = members.create_member(
                cur, first_name=f"Socio{counter['n']}", last_name="Test",
                email=email or f"socio{counter['n']}@test.it", phone=None, actor_id=admin_id,
                issued_on=issued_on or (NOW.date() - timedelta(days=30)),
            )
            if active:
                _activate(cur, r["user"]["id"])
            return r["user"]["id"]

    return factory
