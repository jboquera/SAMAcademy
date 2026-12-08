from dataclasses import replace
from datetime import time

import pytest

from samacademy.domain.errors import CapacityError, ValidationError
from samacademy.domain.schedule import ScheduleSettings, Weekday
from samacademy.domain.student import StudentStatus
from samacademy.domain.timetable import Timetable, schedule_change_conflicts
from tests.conftest import make_student


def full_slot(slot_id: str, capacity: int = 10):
    return [make_student((slot_id,), n=i) for i in range(1, capacity + 1)]


def test_occupancy_counts_active_students_only() -> None:
    students = [make_student(n=1), replace(make_student(n=2), status=StudentStatus.INACTIVE)]
    occupancy = {o.slot.id: o for o in Timetable(ScheduleSettings(), students).occupancy()}
    assert occupancy["MON-1600"].enrolled == 1
    assert occupancy["MON-1600"].free == 9


def test_reserve_rejects_full_slot() -> None:
    timetable = Timetable(ScheduleSettings(), full_slot("MON-1600"))
    with pytest.raises(CapacityError):
        timetable.reserve(["MON-1600"])
    assert timetable.reserve(["mon-1700"]) == ("MON-1700",)


def test_full_slot_is_not_available() -> None:
    available = Timetable(ScheduleSettings(), full_slot("MON-1600")).available()
    assert "MON-1600" not in {o.slot.id for o in available}
    assert len(available) == 19


def test_reserve_validates_count_and_existence() -> None:
    timetable = Timetable(ScheduleSettings(), [])
    with pytest.raises(ValidationError):
        timetable.reserve([])
    with pytest.raises(ValidationError):
        timetable.reserve(["MON-1600", "TUE-1600"])  # se espera 1 sesión
    with pytest.raises(ValidationError):
        timetable.reserve(["SAT-1000"])  # sábado cerrado


def test_suggest_returns_first_free_slot() -> None:
    assert Timetable(ScheduleSettings(), full_slot("MON-1600")).suggest() == ("MON-1700",)


def test_suggest_prefers_different_days_for_several_sessions() -> None:
    settings = ScheduleSettings(sessions_per_week=2)
    assert Timetable(settings, []).suggest() == ("MON-1600", "TUE-1600")


def test_suggest_when_everything_is_full() -> None:
    settings = ScheduleSettings(
        opening_days=(Weekday.MONDAY,), opening_time=time(16), closing_time=time(17), max_students_per_class=1
    )
    with pytest.raises(CapacityError):
        Timetable(settings, [make_student()]).suggest()


def test_schedule_change_conflicts() -> None:
    students = [make_student(("MON-1900",), n=1), make_student(("MON-1900",), n=2)]
    assert schedule_change_conflicts(ScheduleSettings(closing_time=time(21)), students) == []
    problems = schedule_change_conflicts(ScheduleSettings(closing_time=time(19), max_students_per_class=1), students)
    assert any("MON-1900" in p for p in problems)
    assert schedule_change_conflicts(ScheduleSettings(max_students_per_class=1), students)
    assert schedule_change_conflicts(ScheduleSettings(sessions_per_week=2), students)
