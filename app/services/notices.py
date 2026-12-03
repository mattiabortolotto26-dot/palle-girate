"""Avvisi in-app mostrati al socio (nessuna email).

Specifica dell'avviso di scadenza tessera (equilibrio tra "non rompere" e "non dimenticare"):
- da 30 a 8 giorni dalla scadenza: finestra modale al massimo UNA volta a settimana
  (dopo che il socio la chiude, ricompare dopo 7 giorni);
- negli ultimi 7 giorni: finestra modale una volta al giorno;
- sempre: un banner discreto nell'area socio finché la tessera non viene rinnovata.
Penalità: ammonizione e cartellino rosso sono mostrati in una finestra modale a ogni accesso
finché la penalità resta aperta, più un banner permanente.
"""
from datetime import timedelta

from .. import clock
from . import members, penalties


def _expiry_modal_due(ack_at, days_left: int, now) -> bool:
    if ack_at is None:
        return True
    if days_left <= 7:
        return ack_at.date() < now.date()
    return ack_at <= now - timedelta(days=7)


def for_user(cur, user: dict) -> list[dict]:
    now = clock.now()
    out: list[dict] = []
    if user["role"] == "socio":
        card = members.current_card(cur, user["id"])
        info = members.card_info(card, now.date())
        if not info or info["expired"]:
            out.append({
                "key": "tessera_scaduta", "severity": "error", "modal": True,
                "title": "Tessera non valida",
                "message": "La tua tessera è scaduta o assente: non puoi prenotare. Passa al banchetto "
                           "per farne una nuova (10 €).",
            })
        elif info["expiring_soon"]:
            d = info["days_left"]
            out.append({
                "key": "tessera_in_scadenza", "severity": "warning",
                "modal": _expiry_modal_due(user["expiry_notice_ack_at"], d, now),
                "title": "Tessera in scadenza",
                "message": f"La tua tessera n. {info['card_label']} scade il "
                           f"{card['expires_on']:%d/%m/%Y} (tra {d} giorn{'o' if d == 1 else 'i'}). "
                           f"Rinnovala al banchetto (10 €): il nuovo anno parte dalla scadenza attuale, "
                           f"non perdi nessun giorno. Ricorda che non puoi prenotare per date successive alla scadenza.",
                "days_left": d,
            })
        st = penalties.standing(cur, user["id"])
        if st["level"] == "cartellino_rosso":
            out.append({
                "key": "cartellino_rosso", "severity": "error", "modal": True,
                "title": "Cartellino rosso",
                "message": f"Hai {st['strikes']} penalità per mancata presentazione/mancato pagamento, "
                           f"di cui {st['open']} da saldare. Le nuove prenotazioni sono sospese finché non "
                           f"regolarizzi con l'amministratore. Le prenotazioni già fatte restano valide.",
            })
        elif st["open"] > 0:
            out.append({
                "key": "ammonizione", "severity": "warning", "modal": True,
                "title": "Ammonizione",
                "message": "Risulta una prenotazione non pagata (mancata presentazione). Passa al banchetto a "
                           "saldare: alla prossima penalità scatta il cartellino rosso e non potrai più prenotare.",
            })
    return out


def ack_expiry(cur, user_id: int) -> None:
    cur.execute("UPDATE users SET expiry_notice_ack_at = %s WHERE id = %s", (clock.now(), user_id))
