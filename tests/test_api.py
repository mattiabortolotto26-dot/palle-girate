"""Test HTTP: accesso pubblico, login solo per prenotare, permessi admin, attivazione via link."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services import members
from tests.conftest import COURT, PASSWORD, at


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(c, email, pwd=PASSWORD):
    r = c.post("/api/auth/login", json={"identifier": email, "password": pwd})
    assert r.status_code == 200, r.text
    return r


def test_public_pages_without_login(client):
    assert client.get("/").status_code == 200
    sports = client.get("/api/sports").json()
    assert [s["code"] for s in sports] == ["calcio", "tennis", "basket", "bocce"]
    assert [(s["duration_min"], s["last_start"], s["price_cents"]) for s in sports] == [
        (90, "21:30", 6000), (60, "22:00", 1800), (60, "22:00", 2500), (60, "22:00", 1000)]
    assert sum(len(s["courts"]) for s in sports) == 5
    assert client.get("/api/board").status_code == 200
    assert client.get("/api/courts/tennis-2/slots", params={"date": "2026-12-04"}).status_code == 200


def test_booking_requires_login(client):
    r = client.post("/api/bookings", json={"court_id": 1, "date": "2026-12-04", "start": "10:00"})
    assert r.status_code == 401 and r.json()["code"] == "LOGIN_RICHIESTO"


def test_member_booking_via_api_and_errors(client, make_member):
    make_member(email="g@test.it")
    login(client, "g@test.it")
    r = client.post("/api/bookings", json={"court_id": COURT["calcio"], "date": "2026-12-04", "start": "09:07"})
    assert r.status_code == 422 and r.json()["code"] == "SLOT_NON_VALIDO"
    r = client.post("/api/bookings", json={"court_id": COURT["calcio"], "date": "2026-12-04", "start": "22:00"})
    assert r.json()["code"] == "OLTRE_ORARIO_LIMITE"
    r = client.post("/api/bookings", json={"court_id": COURT["calcio"], "date": "2026-12-04", "start": "21:30"})
    assert r.status_code == 201 and r.json()["ends_at"] == "2026-12-04T23:00"
    assert client.get("/api/me").json()["active_bookings"] == 1
    assert client.get("/api/admin/members").status_code == 403


def test_login_with_card_number(client, make_member):
    uid = make_member()
    with db.tx() as cur:
        n = members.current_card(cur, uid)["card_number"]
    login(client, str(n))
    assert client.get("/api/me").json()["card"]["card_number"] == n


def test_wrong_password(client, make_member):
    make_member(email="x@test.it")
    r = client.post("/api/auth/login", json={"identifier": "x@test.it", "password": "sbagliata"})
    assert r.status_code == 401


def test_admin_flow_create_member_link_activate_book(client, admin_id):
    login(client, "admin@test.it")
    r = client.post("/api/admin/members", json={"first_name": "Tony", "last_name": "Melchiorre",
                                                "email": "tony.melchiorre@26adriatico.it"})
    assert r.status_code == 201
    url = r.json()["activation_url"]
    assert "/#/attiva/" in url
    token = url.rsplit("/", 1)[1]
    anon = TestClient(app)
    assert anon.get(f"/api/activation/{token}").json()["first_name"] == "Tony"
    assert anon.post(f"/api/activation/{token}", json={"password": "Melchiorre26", "password_confirm": "Melchiorre26"}).status_code == 200
    assert anon.post(f"/api/activation/{token}", json={"password": "X1234567", "password_confirm": "X1234567"}).status_code == 409
    login(anon, "tony.melchiorre@26adriatico.it", "Melchiorre26")
    r = anon.post("/api/bookings", json={"court_id": COURT["bocce"], "date": "2026-12-05", "start": "09:00"})
    assert r.status_code == 201
    # l'admin vede nome e cognome, la bacheca pubblica no
    day = client.get("/api/admin/bookings", params={"date": "2026-12-05"}).json()
    assert day[0]["member"] == "Tony Melchiorre"
    assert "Tony" not in TestClient(app).get("/api/board", params={"date": "2026-12-05"}).text


def test_admin_internal_block_and_status(client, admin_id, make_member):
    login(client, "admin@test.it")
    r = client.post("/api/admin/bookings", json={"type": "interna", "court_id": COURT["calcio"], "date": "2026-12-04",
                                                 "start": "14:00", "end": "18:00", "label": "Allenamento Pulcini"})
    assert r.status_code == 201
    board = client.get("/api/board", params={"date": "2026-12-04"}).json()
    calcio = next(c for c in board["courts"] if c["slug"] == "calcio")
    assert calcio["busy"][0]["label"] == "Allenamento Pulcini"
    u = make_member()
    r = client.post("/api/admin/bookings", json={"type": "socio", "user_id": u, "court_id": COURT["tennis-1"],
                                                 "date": "2026-12-04", "start": "10:00"})
    assert r.status_code == 201
    bid = r.json()["id"]
    assert client.post(f"/api/admin/bookings/{bid}/status", json={"status": "pagata"}).json()["status"] == "pagata"


def test_notices_endpoint(client, make_member):
    from datetime import timedelta
    from tests.conftest import NOW
    make_member(email="anna@test.it", issued_on=NOW.date() - timedelta(days=355))
    login(client, "anna@test.it")
    n = client.get("/api/me/notices").json()
    assert n[0]["key"] == "tessera_in_scadenza" and n[0]["modal"]
    assert client.post("/api/me/notices/tessera_in_scadenza/ack").status_code == 200
    assert client.get("/api/me/notices").json()[0]["modal"] is False
    # prenotazione oltre la scadenza (tra 10 giorni) bloccata
    r = client.post("/api/bookings", json={"court_id": COURT["bocce"], "date": at(11, "09:00").date().isoformat(),
                                           "start": "09:00"})
    assert r.status_code == 403 and r.json()["code"] == "TESSERA_NON_VALIDA_ALLA_DATA"
