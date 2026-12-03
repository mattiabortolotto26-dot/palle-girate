"""Dati di prova: utenti in tutti gli stati richiesti e bacheche già popolate.

Le date sono relative al giorno in cui si esegue il seed, così la demo è sempre "viva".
"""
from datetime import date, datetime, time, timedelta

from . import clock, security
from .db import tx
from .services import members

PASSWORD = "PalleGirate2026"
ADMIN_PASSWORD = "Admin2026!"


def _one_year_before(expires_on: date) -> date:
    try:
        return expires_on.replace(year=expires_on.year - 1)
    except ValueError:  # 29 febbraio
        return date(expires_on.year - 1, 2, 28)


def _activate(cur, user_id: int, password: str) -> None:
    now = clock.now()
    cur.execute("UPDATE users SET password_hash = %s, activated_at = %s WHERE id = %s",
                (security.hash_password(password), now, user_id))
    cur.execute("UPDATE activation_tokens SET used_at = %s WHERE user_id = %s", (now, user_id))


def _court(cur, slug: str) -> dict:
    return cur.execute("SELECT c.id, s.duration_min, s.price_cents FROM courts c JOIN sports s ON s.code = c.sport_code "
                       "WHERE c.slug = %s", (slug,)).fetchone()


def _book(cur, admin_id: int, user_id: int | None, slug: str, day: date, hhmm: str, status: str,
          label: str | None = None, end_hhmm: str | None = None) -> int:
    c = _court(cur, slug)
    start = datetime.combine(day, time.fromisoformat(hhmm))
    if user_id:
        end = start + timedelta(minutes=c["duration_min"])
        kind, price = "socio", c["price_cents"]
    else:
        end = datetime.combine(day, time.fromisoformat(end_hhmm))
        kind, price = "interna", 0
    return cur.execute(
        """INSERT INTO bookings (court_id, kind, user_id, label, starts_at, ends_at, status, price_cents,
                                 created_by, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (c["id"], kind, user_id, label, start, end, status, price, user_id or admin_id, start - timedelta(days=5)),
    ).fetchone()["id"]


def _penalty(cur, admin_id: int, user_id: int, booking_id: int, status: str, price: int) -> None:
    now = clock.now()
    cur.execute(
        """INSERT INTO penalties (user_id, booking_id, status, amount_cents, created_by, created_at, resolved_by, resolved_at, note)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (user_id, booking_id, status, price, admin_id, now - timedelta(days=1),
         None if status == "aperta" else admin_id, None if status == "aperta" else now,
         "Saldato al banchetto" if status == "saldata" else None),
    )


def run(verbose: bool = True) -> dict:
    t = clock.today()
    d = lambda n: t + timedelta(days=n)  # noqa: E731
    out = {}
    with tx() as cur:
        # --- amministratori
        adm = members.create_member(cur, first_name="Beppi", last_name="Banchetto", email="admin@pallegirate.it",
                                    phone="0421 000000", actor_id=None, role="admin")["user"]
        _activate(cur, adm["id"], ADMIN_PASSWORD)
        pres = members.create_member(cur, first_name="Presidente", last_name="Palle Girate",
                                     email="presidente@pallegirate.it", phone=None, actor_id=adm["id"],
                                     role="admin")["user"]
        _activate(cur, pres["id"], ADMIN_PASSWORD)
        A = adm["id"]

        def socio(first, last, email, issued_on, active=True):
            r = members.create_member(cur, first_name=first, last_name=last, email=email, phone=None,
                                      actor_id=A, issued_on=issued_on)
            if active:
                _activate(cur, r["user"]["id"], PASSWORD)
            return r

        giulia = socio("Giulia", "Rossi", "giulia.rossi@example.it", d(-100))["user"]["id"]
        marco = socio("Marco", "Bianchi", "marco.bianchi@example.it", d(-200))["user"]["id"]
        luca = socio("Luca", "Verdi", "luca.verdi@example.it", d(-150))["user"]["id"]
        # tessera che scade tra 12 giorni: avviso modale + blocco prenotazioni oltre la scadenza
        anna = socio("Anna", "Neri", "anna.neri@example.it", _one_year_before(d(12)))["user"]["id"]
        # tessera scaduta da 20 giorni: va rilasciata una tessera nuova con nuovo numero
        ernesto = socio("Ernesto", "Pieri", "ernesto.pieri@example.it", d(-385))["user"]["id"]
        # socio appena registrato, non ancora attivato: serve il link monouso
        tony = socio("Tony", "Melchiorre", "tony.melchiorre@example.it", t, active=False)
        out["tony_token"] = tony["token"]

        # --- prenotazioni sulla bacheca
        _book(cur, A, giulia, "tennis-1", d(-2), "18:00", "pagata")
        _book(cur, A, giulia, "tennis-1", d(1), "18:00", "da_pagare")
        _book(cur, A, giulia, "bocce", d(3), "10:00", "da_pagare")
        _book(cur, A, anna, "basket", d(1), "17:00", "da_pagare")
        _book(cur, A, marco, "calcio", d(2), "18:30", "da_pagare")
        _book(cur, A, ernesto, "bocce", d(-25), "09:00", "pagata")

        # Marco: 1 no-show non saldato → AMMONIZIONE
        b = _book(cur, A, marco, "calcio", d(-3), "19:00", "no_show")
        _penalty(cur, A, marco, b, "aperta", 6000)

        # Luca: 2 no-show (uno saldato, uno no) → CARTELLINO ROSSO, ma 2 prenotazioni future restano attive
        b1 = _book(cur, A, luca, "tennis-2", d(-10), "18:00", "no_show")
        _penalty(cur, A, luca, b1, "saldata", 1800)
        b2 = _book(cur, A, luca, "basket", d(-4), "20:00", "no_show")
        _penalty(cur, A, luca, b2, "aperta", 2500)
        _book(cur, A, luca, "tennis-2", d(2), "19:00", "da_pagare")
        _book(cur, A, luca, "calcio", d(5), "20:00", "da_pagare")

        # Oggi (sera): la bacheca di oggi non è mai vuota
        _book(cur, A, marco, "tennis-2", d(0), "21:00", "da_pagare")
        _book(cur, A, anna, "bocce", d(0), "20:00", "da_pagare")
        _book(cur, A, None, "basket", d(0), "18:00", "interna", "Allenamento Under 14", "20:00")

        # Attività interne (solo admin, durata libera)
        _book(cur, A, None, "calcio", d(1), "14:00", "interna", "Allenamento Pulcini", "18:00")
        _book(cur, A, None, "calcio", d(4), "15:00", "interna", "Partita Juniores", "17:00")
        _book(cur, A, None, "bocce", d(6), "15:00", "interna", "Torneo sociale di bocce", "19:00")

    out.update(admin=("admin@pallegirate.it", ADMIN_PASSWORD), password=PASSWORD)
    if verbose:
        print("Seed completato.")
    return out
