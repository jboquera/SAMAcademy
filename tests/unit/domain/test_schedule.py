from datetime import time

import pytest

from samacademy.domain.errors import ValidationError
from samacademy.domain.schedule import ScheduleSettings, Weekday, parse_time


def test_default_settings_match_reference_academy() -> None:
    s = ScheduleSettings()
    assert s.opening_days == (Weekday.MONDAY, Weekday.TUESDAY, Weekday.WEDNESDAY, Weekday.THURSDAY, Weekday.FRIDAY)
    assert (s.opening_time, s.closing_time) == (time(16), time(20))
    assert s.max_students_per_class == 10
    assert s.sessions_per_week == 1
    # 5 días x 4 sesiones de 1 hora
    assert len(s.slots) == 20
    assert [x.id for x in s.slots[:4]] == ["MON-1600", "MON-1700", "MON-1800", "MON-1900"]
    assert s.slots[-1].label == "Viernes 19:00-20:00"


def test_slots_only_include_whole_sessions() -> None:
    s = ScheduleSettings(
        opening_days=(Weekday.SATURDAY,), opening_time=time(10), closing_time=time(12, 30), session_duration_minutes=45
    )
    assert [x.id for x in s.slots] == ["SAT-1000", "SAT-1045", "SAT-1130"]


def test_days_are_sorted_and_deduplicated() -> None:
    s = ScheduleSettings(opening_days=(Weekday.FRIDAY, Weekday.MONDAY, Weekday.FRIDAY))
    assert s.opening_days == (Weekday.MONDAY, Weekday.FRIDAY)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"opening_days": ()},
        {"opening_time": time(20), "closing_time": time(16)},
        {"session_duration_minutes": 5},
        {"max_students_per_class": 0},
        {"sessions_per_week": 0},
        {"opening_time": time(16), "closing_time": time(16, 30), "session_duration_minutes": 60},
        {"opening_days": (Weekday.MONDAY,), "sessions_per_week": 5},
    ],
)
def test_invalid_settings_are_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        ScheduleSettings(**kwargs)


@pytest.mark.parametrize("raw", ["MON", "lun", "Lunes", "LUNES", "monday"])
def test_weekday_aliases(raw: str) -> None:
    assert Weekday.parse(raw) is Weekday.MONDAY


def test_weekday_with_accent() -> None:
    assert Weekday.parse("miércoles") is Weekday.WEDNESDAY
    assert Weekday.parse("MIE") is Weekday.WEDNESDAY


@pytest.mark.parametrize(("raw", "expected"), [("16:00", time(16)), ("9:30", time(9, 30)), ("17", time(17))])
def test_parse_time(raw: str, expected: time) -> None:
    assert parse_time(raw) == expected


def test_parse_time_invalid() -> None:
    with pytest.raises(ValidationError):
        parse_time("25:00")
