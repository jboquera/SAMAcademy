"""Traducción entre DTOs (primitivos) y objetos de dominio."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from samacademy.application.dto import (
    AcademyView,
    AddressInput,
    AddressView,
    GuardianInput,
    GuardianView,
    ScheduleInput,
    ScheduleView,
    SlotView,
    StudentView,
)
from samacademy.domain.academy import Academy
from samacademy.domain.errors import ValidationError
from samacademy.domain.schedule import ScheduleSettings, Weekday, parse_time
from samacademy.domain.student import Address, Guardian, Relationship, Student
from samacademy.domain.timetable import SlotOccupancy


def _as_int(value: int | str, field_name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"Se esperaba un número entero en '{field_name}'.", field_name) from None


def apply_schedule_input(base: ScheduleSettings, changes: ScheduleInput) -> ScheduleSettings:
    def pick(name: str, convert):  # type: ignore[no-untyped-def]
        value = getattr(changes, name)
        return getattr(base, name) if value is None else convert(value)

    return ScheduleSettings(
        opening_days=pick("opening_days", lambda days: tuple(Weekday.parse(d) for d in days)),
        opening_time=pick("opening_time", lambda t: parse_time(t, "opening_time")),
        closing_time=pick("closing_time", lambda t: parse_time(t, "closing_time")),
        session_duration_minutes=pick("session_duration_minutes", lambda v: _as_int(v, "session_duration_minutes")),
        sessions_per_week=pick("sessions_per_week", lambda v: _as_int(v, "sessions_per_week")),
        max_students_per_class=pick("max_students_per_class", lambda v: _as_int(v, "max_students_per_class")),
    )


def to_address(data: AddressInput) -> Address:
    return Address(
        street=data.street,
        postal_code=data.postal_code,
        city=data.city,
        province=data.province,
        country=data.country,
    )


def to_guardian(data: GuardianInput) -> Guardian:
    return Guardian(
        full_name=data.full_name,
        relationship=Relationship.parse(data.relationship),
        phone=data.phone,
        email=data.email,
        id_document=data.id_document,
        is_account_holder=bool(data.is_account_holder),
    )


def schedule_view(settings: ScheduleSettings) -> ScheduleView:
    return ScheduleView(
        opening_days=[d.label for d in settings.opening_days],
        opening_time=f"{settings.opening_time:%H:%M}",
        closing_time=f"{settings.closing_time:%H:%M}",
        session_duration_minutes=settings.session_duration_minutes,
        sessions_per_week=settings.sessions_per_week,
        max_students_per_class=settings.max_students_per_class,
        weekly_slots=len(settings.slots),
        weekly_capacity=len(settings.slots) * settings.max_students_per_class // settings.sessions_per_week,
    )


def academy_view(academy: Academy, active_students: int) -> AcademyView:
    return AcademyView(
        id=academy.id,
        name=academy.name,
        created_at=academy.created_at.isoformat(timespec="seconds"),
        schedule=schedule_view(academy.schedule),
        active_students=active_students,
    )


def slot_view(occupancy: SlotOccupancy) -> SlotView:
    slot = occupancy.slot
    return SlotView(
        id=slot.id,
        weekday=slot.weekday.label,
        start=f"{slot.start:%H:%M}",
        end=f"{slot.end:%H:%M}",
        label=slot.label,
        enrolled=occupancy.enrolled,
        capacity=occupancy.capacity,
        free=occupancy.free,
    )


def student_view(student: Student, settings: ScheduleSettings, today: date) -> StudentView:
    labels = []
    for slot_id in student.slot_ids:
        slot = settings.find_slot(slot_id)
        labels.append(slot.label if slot else f"{slot_id} (fuera del horario actual)")
    a = student.address
    return StudentView(
        id=student.id,
        academy_id=student.academy_id,
        first_name=student.first_name,
        last_name=student.last_name,
        full_name=student.full_name,
        birth_date=student.birth_date.isoformat(),
        age=student.age(today),
        level=student.level,
        status=student.status.value,
        address=AddressView(a.street, a.postal_code, a.city, a.province, a.country),
        guardians=[
            GuardianView(
                full_name=g.full_name,
                relationship=g.relationship.label,
                phone=g.phone,
                email=g.email,
                id_document=g.id_document,
                is_account_holder=g.is_account_holder,
            )
            for g in student.guardians
        ],
        iban_masked=student.iban.masked(),
        slots=list(student.slot_ids),
        slot_labels=labels,
        enrolled_at=student.enrolled_at.isoformat(timespec="seconds"),
    )


def count_active(students: Iterable[Student]) -> int:
    return sum(1 for s in students if s.is_active)
