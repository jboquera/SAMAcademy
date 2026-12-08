"""Puertos: interfaces que la capa de aplicación necesita del exterior.

La infraestructura los implementa (ficheros JSON hoy; PostgreSQL u otra base de
datos mañana) sin que los casos de uso cambien.
"""

from __future__ import annotations

from datetime import datetime
from types import TracebackType
from typing import TYPE_CHECKING, Protocol, Self

from samacademy.domain.academy import Academy
from samacademy.domain.student import Student

if TYPE_CHECKING:  # Evita el import circular con application.security.
    from samacademy.application.security import ApiToken


class AcademyRepository(Protocol):
    def get(self, academy_id: str) -> Academy:
        """Devuelve la academia o lanza ``NotFoundError``."""
        ...

    def exists(self, academy_id: str) -> bool: ...

    def list_all(self) -> list[Academy]: ...

    def save(self, academy: Academy) -> None: ...


class StudentRepository(Protocol):
    def get(self, academy_id: str, student_id: str) -> Student:
        """Devuelve el alumno o lanza ``NotFoundError``."""
        ...

    def list_by_academy(self, academy_id: str) -> list[Student]: ...

    def save(self, student: Student) -> None: ...


class ApiTokenRepository(Protocol):
    def get(self, token_id: str) -> ApiToken:
        """Devuelve el token o lanza ``NotFoundError``."""
        ...

    def list_all(self) -> list[ApiToken]: ...

    def save(self, token: ApiToken) -> None: ...


class UnitOfWork(Protocol):
    """Delimita una transacción.

    Uso::

        with uow_factory() as uow:
            ...
            uow.commit()

    Si no se llama a ``commit`` (o se produce una excepción) no se persiste nada.
    """

    @property
    def academies(self) -> AcademyRepository: ...

    @property
    def students(self) -> StudentRepository: ...

    @property
    def tokens(self) -> ApiTokenRepository: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self) -> UnitOfWork: ...


class Clock(Protocol):
    def now(self) -> datetime:
        """Fecha y hora actual, con zona horaria."""
        ...


class IdGenerator(Protocol):
    def new_id(self) -> str: ...
