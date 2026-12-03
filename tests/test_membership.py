"""Tessere, rinnovo, numerazione progressiva, link monouso, Argon2, avvisi di scadenza."""
from datetime import timedelta

import pytest

from app import clock, db, security
from app.errors import DomainError
from app.services import members, notices
from tests.conftest import NOW, at


def test_card_numbers_are_progressive_and_never_reused(make_member, admin_id):
    a = make_member()
    expired = make_member(issued_on=NOW.date() - timedelta(days=400))
    with db.tx() as cur:
        n_a = members.current_card(cur, a)["card_number"]
        old = members.current_card(cur, expired)["card_number"]
        assert (n_a, old) == (101, 102)
        # tessera scaduta: niente rinnovo, si rilascia una nuova tessera con NUOVO numero
        with pytest.raises(DomainError) as e:
            members.renew(cur, expired, admin_id)
        assert e.value.code == "TESSERA_SCADUTA"
        new = members.issue_new_card(cur, expired, admin_id)
        assert new["card_number"] == 103 and new["issued_on"] == NOW.date()
    c = make_member()
    with db.tx() as cur:
        assert members.current_card(cur, c)["card_number"] == 104  # il 102 non torna mai in uso
        assert cur.execute("SELECT count(*) n FROM memberships WHERE card_number=102").fetchone()["n"] == 1


def test_renewal_only_in_last_month_and_extends_from_expiry(make_member, admin_id):
    u = make_member(issued_on=NOW.date() - timedelta(days=200))
    with db.tx() as cur:
        with pytest.raises(DomainError) as e:
            members.renew(cur, u, admin_id)
        assert e.value.code == "RINNOVO_TROPPO_PRESTO"
    v = make_member(issued_on=NOW.date() - timedelta(days=350))  # scade tra 15 giorni
    with db.tx() as cur:
        old = members.current_card(cur, v)
        renewed = members.renew(cur, v, admin_id)
    assert renewed["card_number"] == old["card_number"]          # stesso numero
    assert renewed["expires_on"] == old["expires_on"].replace(year=old["expires_on"].year + 1)  # nessun giorno perso


def test_still_valid_card_cannot_be_replaced(make_member, admin_id):
    u = make_member()
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.issue_new_card(cur, u, admin_id)
    assert e.value.code == "TESSERA_ANCORA_VALIDA"


def test_activation_link_is_single_use_and_password_is_argon2(admin_id):
    with db.tx() as cur:
        r = members.create_member(cur, first_name="Tony", last_name="Melchiorre", email="tony@test.it",
                                  phone=None, actor_id=admin_id)
        tok = r["token"]
        row = cur.execute("SELECT token_hash FROM activation_tokens WHERE user_id=%s", (r["user"]["id"],)).fetchone()
        assert row["token_hash"] != tok and len(row["token_hash"]) == 64  # nel DB solo l'hash
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.consume_token(cur, tok, "Segreta123", "Segreta124")
    assert e.value.code == "PASSWORD_DIVERSE"
    with db.tx() as cur:
        members.consume_token(cur, tok, "Segreta123", "Segreta123")
        h = cur.execute("SELECT password_hash FROM users WHERE email='tony@test.it'").fetchone()["password_hash"]
    assert h.startswith("$argon2id$") and "Segreta123" not in h
    assert security.verify_password(h, "Segreta123") and not security.verify_password(h, "segreta123")
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.consume_token(cur, tok, "Altra12345", "Altra12345")
    assert e.value.code == "LINK_GIA_USATO"


def test_same_password_different_hashes():
    assert security.hash_password("uguale123") != security.hash_password("uguale123")  # salt casuale


def test_new_link_revokes_previous_and_expires(admin_id):
    with db.tx() as cur:
        r = members.create_member(cur, first_name="A", last_name="B", email="ab@test.it", phone=None, actor_id=admin_id)
        tok2, purpose = members.new_link(cur, r["user"]["id"], admin_id)
    assert purpose == "attivazione"
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.inspect_token(cur, r["token"])
    assert e.value.code == "LINK_REVOCATO"
    clock.set_now(NOW + timedelta(days=8))
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.inspect_token(cur, tok2)
    assert e.value.code == "LINK_SCADUTO"


def test_duplicate_email(admin_id, make_member):
    make_member(email="dup@test.it")
    with db.tx() as cur, pytest.raises(DomainError) as e:
        members.create_member(cur, first_name="X", last_name="Y", email="DUP@test.it", phone=None, actor_id=admin_id)
    assert e.value.code == "EMAIL_GIA_REGISTRATA"


def _expiry_notice(uid):
    with db.tx() as cur:
        user = cur.execute("SELECT * FROM users WHERE id=%s", (uid,)).fetchone()
        return next((n for n in notices.for_user(cur, user) if n["key"] == "tessera_in_scadenza"), None)


def test_expiry_notice_frequency(make_member):
    far = make_member()
    assert _expiry_notice(far) is None
    u = make_member(issued_on=NOW.date() - timedelta(days=345))  # scade tra 20 giorni
    n = _expiry_notice(u)
    assert n and n["modal"] and n["days_left"] == 20
    with db.tx() as cur:
        notices.ack_expiry(cur, u)
    assert _expiry_notice(u)["modal"] is False                       # chiuso: non riappare subito
    clock.set_now(NOW + timedelta(days=6))
    assert _expiry_notice(u)["modal"] is False
    clock.set_now(NOW + timedelta(days=7))
    assert _expiry_notice(u)["modal"] is True                        # dopo una settimana
    with db.tx() as cur:
        notices.ack_expiry(cur, u)
    clock.set_now(at(14, "09:00"))                                    # ultimi 7 giorni: una volta al giorno
    assert _expiry_notice(u)["modal"] is True
    with db.tx() as cur:
        notices.ack_expiry(cur, u)
    assert _expiry_notice(u)["modal"] is False
    clock.set_now(at(15, "09:00"))
    assert _expiry_notice(u)["modal"] is True
