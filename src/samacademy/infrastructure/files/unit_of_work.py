"""Repositorios y unidad de trabajo sobre ficheros JSON.

Estructura en disco (un directorio por academia = aislamiento por tenant)::

    <data_dir>/
      academies/
        <academy_id>/
          academy.json
          students/
            <student_id>.json
      security/
        api_tokens/
          <token_id>.json     # solo el hash del secreto

Las escrituras se acumulan en la sesión y solo se vuelcan a disco en
``commit()``, bajo un cerrojo exclusivo que se mantiene toda la transacción.
"""

from __future__ import annotations

import re
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from types import TracebackType
from typing import Any, Self

from samacademy.application.security import ApiToken
from samacademy.domain.academy import Academy, normalize_academy_id
from samacademy.domain.errors import NotFoundError, ValidationError
from samacademy.domain.student import Student
from samacademy.infrastructure.files.store import JsonDocumentStore
from samacademy.infrastructure.serialization import (
    academy_from_dict,
    academy_to_dict,
    student_from_dict,
    student_to_dict,
    token_from_dict,
    token_to_dict,
)

ACADEMIES = PurePosixPath("academies")
API_TOKENS = PurePosixPath("security") / "api_tokens"
_HEX_ID = re.compile(r"[0-9a-f]{32}")


def _academy_dir(academy_id: str) -> PurePosixPath:
    # Validar aquí también evita path traversal aunque el caso de uso lo olvide.
    try:
        return ACADEMIES / normalize_academy_id(academy_id)
    except ValidationError:
        raise NotFoundError(f"No existe la academia '{academy_id}'.") from None


class _Session:
    """Lecturas que ven las escrituras pendientes; escrituras diferidas."""

    def __init__(self, store: JsonDocumentStore) -> None:
        self._store = store
        self._pending: dict[PurePosixPath, dict[str, Any]] = {}

    def read(self, key: PurePosixPath) -> dict[str, Any] | None:
        return self._pending.get(key) or self._store.read(key)

    def list_keys(self, folder: PurePosixPath) -> list[PurePosixPath]:
        keys = set(self._store.list_keys(folder))
        keys.update(k for k in self._pending if k.parent == folder)
        return sorted(keys)

    def list_folders(self, folder: PurePosixPath) -> list[PurePosixPath]:
        folders = set(self._store.list_folders(folder))
        folders.update(k.parent for k in self._pending if k.parent.parent == folder)
        return sorted(folders)

    def stage(self, key: PurePosixPath, data: dict[str, Any]) -> None:
        self._pending[key] = data

    def flush(self) -> None:
        for key, data in self._pending.items():
            self._store.write(key, data)
        self._pending.clear()


class FileAcademyRepository:
    def __init__(self, session: _Session) -> None:
        self._session = session

    def get(self, academy_id: str) -> Academy:
        data = self._session.read(_academy_dir(academy_id) / "academy.json")
        if data is None:
            raise NotFoundError(f"No existe la academia '{academy_id}'.")
        return academy_from_dict(data)

    def exists(self, academy_id: str) -> bool:
        try:
            self.get(academy_id)
        except NotFoundError:
            return False
        return True

    def list_all(self) -> list[Academy]:
        academies = []
        for folder in self._session.list_folders(ACADEMIES):
            data = self._session.read(folder / "academy.json")
            if data is not None:
                academies.append(academy_from_dict(data))
        return sorted(academies, key=lambda a: a.id)

    def save(self, academy: Academy) -> None:
        self._session.stage(_academy_dir(academy.id) / "academy.json", academy_to_dict(academy))


class FileStudentRepository:
    def __init__(self, session: _Session) -> None:
        self._session = session

    def get(self, academy_id: str, student_id: str) -> Student:
        sid = (student_id or "").strip().lower()
        data = None
        if _HEX_ID.fullmatch(sid):
            data = self._session.read(_academy_dir(academy_id) / "students" / f"{sid}.json")
        if data is None:
            raise NotFoundError(f"No existe el alumno '{student_id}' en la academia '{academy_id}'.")
        return student_from_dict(data)

    def list_by_academy(self, academy_id: str) -> list[Student]:
        folder = _academy_dir(academy_id) / "students"
        students = []
        for key in self._session.list_keys(folder):
            data = self._session.read(key)
            if data is not None:
                students.append(student_from_dict(data))
        return students

    def save(self, student: Student) -> None:
        key = _academy_dir(student.academy_id) / "students" / f"{student.id}.json"
        self._session.stage(key, student_to_dict(student))


class FileApiTokenRepository:
    def __init__(self, session: _Session) -> None:
        self._session = session

    def get(self, token_id: str) -> ApiToken:
        tid = (token_id or "").strip().lower()
        data = self._session.read(API_TOKENS / f"{tid}.json") if _HEX_ID.fullmatch(tid) else None
        if data is None:
            raise NotFoundError(f"No existe el token '{token_id}'.")
        return token_from_dict(data)

    def list_all(self) -> list[ApiToken]:
        tokens = []
        for key in self._session.list_keys(API_TOKENS):
            data = self._session.read(key)
            if data is not None:
                tokens.append(token_from_dict(data))
        return tokens

    def save(self, token: ApiToken) -> None:
        self._session.stage(API_TOKENS / f"{token.id}.json", token_to_dict(token))


class FileUnitOfWork:
    academies: FileAcademyRepository
    students: FileStudentRepository
    tokens: FileApiTokenRepository

    def __init__(self, data_dir: Path) -> None:
        self._store = JsonDocumentStore(data_dir)
        self._stack: ExitStack | None = None

    def __enter__(self) -> Self:
        self._stack = ExitStack()
        self._stack.enter_context(self._store.exclusive_lock())
        self._session = _Session(self._store)
        self.academies = FileAcademyRepository(self._session)
        self.students = FileStudentRepository(self._session)
        self.tokens = FileApiTokenRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # Sin commit explícito no se escribe nada (rollback implícito).
        assert self._stack is not None
        self._stack.close()
        self._stack = None

    def commit(self) -> None:
        self._session.flush()
