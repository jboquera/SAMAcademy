"""Implementación en memoria de los puertos de persistencia.

Útil para tests de casos de uso y como referencia para nuevos adaptadores.
"""

from __future__ import annotations

from types import TracebackType
from typing import Self

from samacademy.application.security import ApiToken
from samacademy.domain.academy import Academy
from samacademy.domain.errors import NotFoundError
from samacademy.domain.student import Student


class InMemoryAcademyRepository:
    def __init__(self, items: dict[str, Academy]) -> None:
        self._items = items

    def get(self, academy_id: str) -> Academy:
        try:
            return self._items[academy_id]
        except KeyError:
            raise NotFoundError(f"No existe la academia '{academy_id}'.") from None

    def exists(self, academy_id: str) -> bool:
        return academy_id in self._items

    def list_all(self) -> list[Academy]:
        return sorted(self._items.values(), key=lambda a: a.id)

    def save(self, academy: Academy) -> None:
        self._items[academy.id] = academy


class InMemoryStudentRepository:
    def __init__(self, items: dict[tuple[str, str], Student]) -> None:
        self._items = items

    def get(self, academy_id: str, student_id: str) -> Student:
        try:
            return self._items[(academy_id, student_id)]
        except KeyError:
            raise NotFoundError(f"No existe el alumno '{student_id}'.") from None

    def list_by_academy(self, academy_id: str) -> list[Student]:
        return [s for (aid, _), s in self._items.items() if aid == academy_id]

    def save(self, student: Student) -> None:
        self._items[(student.academy_id, student.id)] = student


class InMemoryApiTokenRepository:
    def __init__(self, items: dict[str, ApiToken]) -> None:
        self._items = items

    def get(self, token_id: str) -> ApiToken:
        try:
            return self._items[token_id]
        except KeyError:
            raise NotFoundError(f"No existe el token '{token_id}'.") from None

    def list_all(self) -> list[ApiToken]:
        return list(self._items.values())

    def save(self, token: ApiToken) -> None:
        self._items[token.id] = token


class InMemoryUnitOfWork:
    """Comparte el estado entre instancias a través de ``InMemoryDatabase``."""

    academies: InMemoryAcademyRepository
    students: InMemoryStudentRepository
    tokens: InMemoryApiTokenRepository

    def __init__(self, db: InMemoryDatabase) -> None:
        self._db = db

    def __enter__(self) -> Self:
        self._academies = dict(self._db.academies)
        self._students = dict(self._db.students)
        self.academies = InMemoryAcademyRepository(self._academies)
        self._tokens = dict(self._db.tokens)
        self.students = InMemoryStudentRepository(self._students)
        self.tokens = InMemoryApiTokenRepository(self._tokens)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        pass

    def commit(self) -> None:
        self._db.academies = dict(self._academies)
        self._db.students = dict(self._students)
        self._db.tokens = dict(self._tokens)


class InMemoryDatabase:
    def __init__(self) -> None:
        self.academies: dict[str, Academy] = {}
        self.students: dict[tuple[str, str], Student] = {}
        self.tokens: dict[str, ApiToken] = {}

    def unit_of_work(self) -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(self)
