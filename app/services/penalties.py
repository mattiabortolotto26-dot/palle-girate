"""Ammonizione e cartellino rosso.

Definizioni (vedi SRS §RF-PEN):
- penalità "valida" = stato 'aperta' o 'saldata' (una 'giustificata' non conta);
- penalità "aperta"  = no-show non ancora saldato all'amministratore.

Livello del socio:
- CARTELLINO ROSSO: penalità valide >= 2 e almeno una aperta  → niente nuove prenotazioni
- AMMONIZIONE:       almeno una penalità valida, ma non rosso   → avviso, può prenotare
- NESSUNA:           nessuna penalità valida
Le prenotazioni future già esistenti non vengono MAI toccate automaticamente.
"""
from .. import clock
from ..errors import Conflict, NotFound

RED_CARD_THRESHOLD = 2


def standing(cur, user_id: int) -> dict:
    row = cur.execute(
        """SELECT count(*) FILTER (WHERE status IN ('aperta','saldata')) AS strikes,
                  count(*) FILTER (WHERE status = 'aperta')               AS open
           FROM penalties WHERE user_id = %s""",
        (user_id,),
    ).fetchone()
    strikes, open_ = row["strikes"], row["open"]
    if strikes >= RED_CARD_THRESHOLD and open_ > 0:
        level = "cartellino_rosso"
    elif strikes >= 1:
        level = "ammonizione"
    else:
        level = "nessuna"
    return {"level": level, "strikes": strikes, "open": open_, "can_book": level != "cartellino_rosso"}


def create_for_booking(cur, booking: dict, actor_id: int) -> int:
    row = cur.execute(
        """INSERT INTO penalties (user_id, booking_id, amount_cents, created_by, created_at)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (booking["user_id"], booking["id"], booking["price_cents"], actor_id, clock.now()),
    ).fetchone()
    return row["id"]


def resolve(cur, penalty_id: int, action: str, actor_id: int, note: str | None = None) -> dict:
    """action = 'saldata' (il socio ha pagato) | 'giustificata' (eccezione accettata dall'admin)."""
    if action not in ("saldata", "giustificata"):
        raise Conflict("AZIONE_NON_VALIDA", "Azione ammessa: saldata oppure giustificata.")
    pen = cur.execute("SELECT * FROM penalties WHERE id = %s", (penalty_id,)).fetchone()
    if not pen:
        raise NotFound("PENALITA_INESISTENTE", "Penalità non trovata.")
    # lock in ordine: utente → penalità (stesso ordine usato in tutta l'applicazione)
    cur.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (pen["user_id"],))
    pen = cur.execute("SELECT * FROM penalties WHERE id = %s FOR UPDATE", (penalty_id,)).fetchone()
    if pen["status"] != "aperta" and not (pen["status"] == "saldata" and action == "giustificata"):
        raise Conflict("PENALITA_GIA_CHIUSA", "La penalità è già stata chiusa.")
    now = clock.now()
    cur.execute(
        "UPDATE penalties SET status = %s, resolved_by = %s, resolved_at = %s, note = coalesce(%s, note) WHERE id = %s",
        (action, actor_id, now, note, penalty_id),
    )
    # La prenotazione resta 'no_show' (storico veritiero); il saldo è registrato sulla penalità.
    return standing(cur, pen["user_id"])
