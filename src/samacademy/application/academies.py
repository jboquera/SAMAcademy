"""Casos de uso de gestión de academias (exclusivos del superusuario)."""

from __future__ import annotations

from samacademy.application.dto import AcademyView, CreateAcademyCommand, UpdateScheduleCommand
from samacademy.application.mappers import academy_view, apply_schedule_input, count_active
from samacademy.application.ports import Clock, UnitOfWorkFactory
from samacademy.domain.academy import Academy, normalize_academy_id
from samacademy.domain.errors import ConflictError
from samacademy.domain.schedule import ScheduleSettings
from samacademy.domain.timetable import schedule_change_conflicts


class CreateAcademy:
    def __init__(self, uow: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def execute(self, command: CreateAcademyCommand) -> AcademyView:
        academy = Academy(
            id=command.academy_id,
            name=command.name,
            schedule=apply_schedule_input(ScheduleSettings(), command.schedule),
            created_at=self._clock.now(),
        )
        with self._uow() as uow:
            if uow.academies.exists(academy.id):
                raise ConflictError(f"Ya existe una academia con el identificador '{academy.id}'.")
            uow.academies.save(academy)
            uow.commit()
        return academy_view(academy, active_students=0)


class UpdateSchedule:
    """Cambia la configuración horaria sin dejar alumnos en situación inválida."""

    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self, command: UpdateScheduleCommand) -> AcademyView:
        academy_id = normalize_academy_id(command.academy_id)
        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            new_schedule = apply_schedule_input(academy.schedule, command.schedule)
            students = uow.students.list_by_academy(academy_id)
            problems = schedule_change_conflicts(new_schedule, students)
            if problems:
                raise ConflictError("No se puede aplicar el nuevo horario:\n  - " + "\n  - ".join(problems))
            updated = academy.with_schedule(new_schedule)
            uow.academies.save(updated)
            uow.commit()
        return academy_view(updated, count_active(students))


class GetAcademy:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self, academy_id: str) -> AcademyView:
        academy_id = normalize_academy_id(academy_id)
        with self._uow() as uow:
            academy = uow.academies.get(academy_id)
            students = uow.students.list_by_academy(academy_id)
        return academy_view(academy, count_active(students))


class ListAcademies:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self) -> list[AcademyView]:
        with self._uow() as uow:
            return [academy_view(a, count_active(uow.students.list_by_academy(a.id))) for a in uow.academies.list_all()]
