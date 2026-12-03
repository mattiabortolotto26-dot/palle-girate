"""Test unitari delle regole temporali pure (nessun database)."""
from datetime import date, datetime, time

import pytest

from app import rules
from app.errors import DomainError

CALCIO = rules.SportRule("calcio", "Calcio", 90, time(21, 30), 6000)
TENNIS = rules.SportRule("tennis", "Tennis", 60, time(22, 0), 1800)
NOW = datetime(2026, 12, 3, 10, 0)


def code(fn, *a):
    with pytest.raises(DomainError) as e:
        fn(*a)
    return e.value.code


def test_candidate_starts_every_15_minutes_from_9():
    starts = rules.candidate_starts(TENNIS, date(2026, 12, 4))
    assert starts[0].time() == time(9, 0)
    assert starts[1].time() == time(9, 15)
    assert starts[-1].time() == time(22, 0)
    assert all(s.minute in (0, 15, 30, 45) for s in starts)
    assert len(starts) == 53


def test_candidate_starts_calcio_stop_at_2130():
    starts = rules.candidate_starts(CALCIO, date(2026, 12, 4))
    assert starts[-1].time() == time(21, 30)
    assert rules.end_for(CALCIO, starts[-1]).time() == time(23, 0)


@pytest.mark.parametrize("hhmm", ["10:07", "10:01", "10:14", "10:59"])
def test_off_grid_rejected(hhmm):
    s = datetime.combine(date(2026, 12, 4), time.fromisoformat(hhmm))
    assert code(rules.check_member_start, TENNIS, s, NOW, 14) == "SLOT_NON_VALIDO"


def test_limits_per_sport():
    d = date(2026, 12, 4)
    assert rules.check_member_start(CALCIO, datetime.combine(d, time(21, 30)), NOW, 14).time() == time(23, 0)
    assert code(rules.check_member_start, CALCIO, datetime.combine(d, time(21, 45)), NOW, 14) == "OLTRE_ORARIO_LIMITE"
    assert code(rules.check_member_start, CALCIO, datetime.combine(d, time(22, 0)), NOW, 14) == "OLTRE_ORARIO_LIMITE"
    assert rules.check_member_start(TENNIS, datetime.combine(d, time(22, 0)), NOW, 14).time() == time(23, 0)
    assert rules.check_member_start(TENNIS, datetime.combine(d, time(21, 45)), NOW, 14).time() == time(22, 45)
    assert code(rules.check_member_start, TENNIS, datetime.combine(d, time(22, 15)), NOW, 14) == "OLTRE_ORARIO_LIMITE"
    assert code(rules.check_member_start, TENNIS, datetime.combine(d, time(23, 0)), NOW, 14) == "OLTRE_ORARIO_LIMITE"
    assert code(rules.check_member_start, TENNIS, datetime.combine(d, time(8, 45)), NOW, 14) == "FUORI_ORARIO"


def test_window_14_days():
    ok = datetime(2026, 12, 17, 9, 0)
    assert rules.check_member_start(TENNIS, ok, NOW, 14)
    assert code(rules.check_member_start, TENNIS, datetime(2026, 12, 18, 9, 0), NOW, 14) == "OLTRE_FINESTRA"
    assert code(rules.check_member_start, TENNIS, datetime(2026, 12, 3, 10, 0), NOW, 14) == "NEL_PASSATO"


def test_add_one_year_and_validity():
    assert rules.add_one_year(date(2026, 6, 14)) == date(2027, 6, 14)
    assert rules.add_one_year(date(2028, 2, 29)) == date(2029, 3, 1)
    assert rules.card_valid_on(date(2026, 1, 1), date(2027, 1, 1), date(2026, 12, 31))
    assert not rules.card_valid_on(date(2026, 1, 1), date(2027, 1, 1), date(2027, 1, 1))


def test_internal_interval():
    rules.check_internal_interval(datetime(2026, 12, 4, 14), datetime(2026, 12, 4, 18), NOW)
    assert code(rules.check_internal_interval, datetime(2026, 12, 4, 14, 10), datetime(2026, 12, 4, 18), NOW) == "SLOT_NON_VALIDO"
    assert code(rules.check_internal_interval, datetime(2026, 12, 4, 22), datetime(2026, 12, 4, 23, 15), NOW) == "FUORI_ORARIO"
