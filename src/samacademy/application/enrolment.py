"""Casos de uso de matriculación (alta de alumnos) y consulta de horarios."""

from __future__ import annotations

from datetime import date

from samacademy.application.dto import EnrolStudentCommand, SlotView, StudentView
from samacademy.application.mappers import slot_view, student_view, to_address, to_guardian
from samacademy.application.ports import Clock, IdGenerator, UnitOfWorkFactory
from samacademy.domain.academy import normalize_academy_id
from samacademy.domain.errors import ConflictError
from samacademy.domain.iban import Iban
from samacademy.domain.student import Student, parse_birth_date
from samacademy.domain.text import fold
from samacademy.domain.timetable import Timetable


class ListSlots:
    """Franjas semanales de una academia con su ocupación."""

    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self, academy_id: str, only_available: bool = False) -> list[SlotView]:
        academy_id = normalize_academy_id(academy_id)
        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            timetable = Timetable(academy.schedule, uow.students.list_by_academy(academy_id))
        rows = timetable.available() if only_available else timetable.occupancy()
        return [slot_view(o) for o in rows]


class EnrolStudent:
    """Da de alta un alumno y le asigna sus franjas semanales.

    La comprobación de plazas y la escritura ocurren dentro de la misma unidad
    de trabajo, así dos altas simultáneas no pueden sobrepasar la capacidad.
    """

    def __init__(self, uow: UnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def execute(self, command: EnrolStudentCommand) -> StudentView:
        academy_id = normalize_academy_id(command.academy_id)
        now = self._clock.now()
        # Validación de datos personales antes de tomar el cerrojo.
        address = to_address(command.address)
        guardians = tuple(to_guardian(g) for g in command.guardians)
        iban = Iban.parse(command.iban)
        birth_date = parse_birth_date(command.birth_date)

        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            existing = uow.students.list_by_academy(academy_id)
            _ensure_not_duplicated(existing, command.first_name, command.last_name, birth_date)
            timetable = Timetable(academy.schedule, existing)
            slot_ids = timetable.suggest() if command.slot_ids is None else timetable.reserve(command.slot_ids)
            student = Student(
                id=self._ids.new_id(),
                academy_id=academy_id,
                first_name=command.first_name,
                last_name=command.last_name,
                birth_date=birth_date,
                address=address,
                guardians=guardians,
                iban=iban,
                slot_ids=slot_ids,
                enrolled_at=now,
                level=command.level,
            )
            uow.students.save(student)
            uow.commit()
        return student_view(student, academy.schedule, now.date())


def _ensure_not_duplicated(students: list[Student], first_name: str, last_name: str, birth_date: date) -> None:
    key = (fold(first_name), fold(last_name), birth_date)
    for s in students:
        if s.is_active and (fold(s.first_name), fold(s.last_name), s.birth_date) == key:
            raise ConflictError(
                f"Ya existe un alumno activo llamado {s.full_name} con la misma fecha de nacimiento (ID {s.id})."
            )


class ListStudents:
    def __init__(self, uow: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def execute(self, academy_id: str) -> list[StudentView]:
        academy_id = normalize_academy_id(academy_id)
        today = self._clock.now().date()
        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            students = uow.students.list_by_academy(academy_id)
        students.sort(key=lambda s: (s.last_name.lower(), s.first_name.lower()))
        return [student_view(s, academy.schedule, today) for s in students]


class GetStudent:
    def __init__(self, uow: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def execute(self, academy_id: str, student_id: str) -> StudentView:
        academy_id = normalize_academy_id(academy_id)
        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            student = uow.students.get(academy_id, student_id)
        return student_view(student, academy.schedule, self._clock.now().date())
