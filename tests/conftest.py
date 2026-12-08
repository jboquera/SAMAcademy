from __future__ import annotations

import itertools
from datetime import UTC, date, datetime

import pytest

from samacademy.application.dto import AddressInput, EnrolStudentCommand, GuardianInput
from samacademy.bootstrap import Application, build_application
from samacademy.domain.iban import Iban
from samacademy.domain.student import Address, Guardian, Relationship, Student
from samacademy.infrastructure.memory import InMemoryDatabase

VALID_IBAN = "ES9121000418450200051332"
NOW = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)


class FixedClock:
    def __init__(self, now: datetime = NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class SequentialIds:
    def __init__(self) -> None:
        self._counter = itertools.count(1)

    def new_id(self) -> str:
        return f"{next(self._counter):032x}"


def make_student(slot_ids: tuple[str, ...] = ("MON-1600",), *, n: int = 1, academy_id: str = "demo") -> Student:
    return Student(
        id=f"{n:032x}",
        academy_id=academy_id,
        first_name=f"Alumno{n}",
        last_name="Prueba",
        birth_date=date(2016, 1, 1),
        address=Address("Calle Mayor 1", "46001", "Valencia"),
        guardians=(Guardian("Ana Prueba", Relationship.MOTHER, "600111222", is_account_holder=True),),
        iban=Iban(VALID_IBAN),
        slot_ids=slot_ids,
        enrolled_at=NOW,
    )


def enrol_command(n: int = 1, slot_ids: list[str] | None = None, academy_id: str = "demo") -> EnrolStudentCommand:
    return EnrolStudentCommand(
        academy_id=academy_id,
        first_name=f"Alumno{n}",
        last_name="Prueba",
        birth_date="2016-05-10",
        address=AddressInput("Calle Mayor 1", "46001", "Valencia", "Valencia"),
        guardians=[GuardianInput("Ana Prueba", "madre", "600 111 222", is_account_holder=True)],
        iban="es91 2100 0418 4502 0005 1332",
        slot_ids=slot_ids,
    )


@pytest.fixture
def app() -> Application:
    db = InMemoryDatabase()
    return build_application(db.unit_of_work, clock=FixedClock(), ids=SequentialIds())
