"""Regole temporali pure (senza database): scaglioni, orari, finestra, validità tessera.

Tutte le funzioni sono deterministiche e testabili in isolamento.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .errors import DomainError

OPENING = time(9, 0)
CLOSING = time(23, 0)
STEP_MIN = 15


@dataclass(frozen=True)
class SportRule:
    code: str
    name: str
    duration_min: int
    last_start: time
    price_cents: int


def is_on_grid(t: datetime | time) -> bool:
    return t.minute % STEP_MIN == 0 and t.second == 0 and getattr(t, "microsecond", 0) == 0


def candidate_starts(sport: SportRule, day: date) -> list[datetime]:
    """Tutti gli orari di inizio ammessi per lo sport in quel giorno (09:00 → limite, ogni 15')."""
    out, cur = [], datetime.combine(day, OPENING)
    last = datetime.combine(day, sport.last_start)
    while cur <= last:
        out.append(cur)
        cur += timedelta(minutes=STEP_MIN)
    return out


def end_for(sport: SportRule, start: datetime) -> datetime:
    return start + timedelta(minutes=sport.duration_min)


def check_member_start(sport: SportRule, start: datetime, now: datetime, window_days: int) -> datetime:
    """Valida l'orario di inizio di una prenotazione socio. Ritorna l'orario di fine."""
    if not is_on_grid(start):
        raise DomainError(
            "SLOT_NON_VALIDO",
            "Gli orari di inizio sono a scaglioni di 15 minuti (:00, :15, :30, :45).",
        )
    if start.time() < OPENING:
        raise DomainError("FUORI_ORARIO", "La struttura apre alle 09:00.")
    if start.time() > sport.last_start:
        end = end_for(sport, start)
        raise DomainError(
            "OLTRE_ORARIO_LIMITE",
            f"{sport.name}: l'ultimo inizio prenotabile è alle {sport.last_start:%H:%M} "
            f"(durata {sport.duration_min} min, chiusura tassativa alle 23:00; "
            f"iniziando alle {start:%H:%M} si finirebbe alle {end:%H:%M}).",
        )
    if start <= now:
        raise DomainError("NEL_PASSATO", "Non si può prenotare un orario già iniziato o passato.")
    if start.date() > now.date() + timedelta(days=window_days):
        raise DomainError(
            "OLTRE_FINESTRA",
            f"Si può prenotare al massimo {window_days} giorni in avanti "
            f"(fino al {(now.date() + timedelta(days=window_days)):%d/%m/%Y}).",
        )
    return end_for(sport, start)


def check_internal_interval(start: datetime, end: datetime, now: datetime) -> None:
    """Blocchi interni dell'admin: durata libera ma sempre a scaglioni di 15' e dentro 09:00–23:00."""
    if not (is_on_grid(start) and is_on_grid(end)):
        raise DomainError("SLOT_NON_VALIDO", "Inizio e fine devono essere a scaglioni di 15 minuti.")
    if end <= start:
        raise DomainError("INTERVALLO_NON_VALIDO", "La fine deve essere successiva all'inizio.")
    if start.date() != end.date() or start.time() < OPENING or end.time() > CLOSING:
        raise DomainError("FUORI_ORARIO", "Il blocco deve stare tra le 09:00 e le 23:00 dello stesso giorno.")
    if start <= now:
        raise DomainError("NEL_PASSATO", "Non si può bloccare un orario già iniziato o passato.")


def add_one_year(d: date) -> date:
    """Un anno solare: 14/06/2026 → 14/06/2027; 29/02 → 01/03 (il giorno in più è regalato)."""
    try:
        return d.replace(year=d.year + 1)
    except ValueError:
        return date(d.year + 1, 3, 1)


def card_valid_on(issued_on: date, expires_on: date, day: date) -> bool:
    """expires_on è il primo giorno NON valido."""
    return issued_on <= day < expires_on
