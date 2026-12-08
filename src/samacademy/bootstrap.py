"""Composition root: el único lugar donde se eligen las implementaciones concretas.

Tanto la CLI como la API HTTP llaman a ``build_application`` y usan los
mismos casos de uso. Para cambiar a una base de datos basta con pasar otra
factoría de ``UnitOfWork``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from samacademy.application.academies import CreateAcademy, GetAcademy, ListAcademies, UpdateSchedule
from samacademy.application.enrolment import EnrolStudent, GetStudent, ListSlots, ListStudents
from samacademy.application.ports import Clock, IdGenerator, UnitOfWorkFactory
from samacademy.application.security import AuthenticateToken, IssueApiToken, ListApiTokens, RevokeApiToken
from samacademy.infrastructure.files.unit_of_work import FileUnitOfWork
from samacademy.infrastructure.system import SystemClock, UuidGenerator

DATA_DIR_ENV = "SAMACADEMY_DATA_DIR"


@dataclass(frozen=True, slots=True)
class Application:
    create_academy: CreateAcademy
    update_schedule: UpdateSchedule
    get_academy: GetAcademy
    list_academies: ListAcademies
    list_slots: ListSlots
    enrol_student: EnrolStudent
    list_students: ListStudents
    get_student: GetStudent
    issue_token: IssueApiToken
    list_tokens: ListApiTokens
    revoke_token: RevokeApiToken
    authenticate: AuthenticateToken


def default_data_dir() -> Path:
    return Path(os.environ.get(DATA_DIR_ENV) or Path.cwd() / "data")


def build_application(
    uow_factory: UnitOfWorkFactory,
    clock: Clock | None = None,
    ids: IdGenerator | None = None,
) -> Application:
    clock = clock or SystemClock()
    ids = ids or UuidGenerator()
    return Application(
        create_academy=CreateAcademy(uow_factory, clock),
        update_schedule=UpdateSchedule(uow_factory),
        get_academy=GetAcademy(uow_factory),
        list_academies=ListAcademies(uow_factory),
        list_slots=ListSlots(uow_factory),
        enrol_student=EnrolStudent(uow_factory, clock, ids),
        list_students=ListStudents(uow_factory, clock),
        get_student=GetStudent(uow_factory, clock),
        issue_token=IssueApiToken(uow_factory, clock, ids),
        list_tokens=ListApiTokens(uow_factory),
        revoke_token=RevokeApiToken(uow_factory, clock),
        authenticate=AuthenticateToken(uow_factory),
    )


def build_file_application(data_dir: Path | None = None) -> Application:
    directory = Path(data_dir) if data_dir else default_data_dir()
    return build_application(lambda: FileUnitOfWork(directory))
