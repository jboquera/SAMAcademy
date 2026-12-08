import json
import os
import stat
from pathlib import Path

import pytest

from samacademy.application.dto import CreateAcademyCommand
from samacademy.bootstrap import build_application
from samacademy.domain.errors import NotFoundError
from samacademy.infrastructure.files.unit_of_work import FileUnitOfWork
from tests.conftest import FixedClock, SequentialIds, enrol_command, make_student


def file_app(tmp_path: Path):  # type: ignore[no-untyped-def]
    return build_application(lambda: FileUnitOfWork(tmp_path), clock=FixedClock(), ids=SequentialIds())


def test_round_trip_through_files(tmp_path: Path) -> None:
    app = file_app(tmp_path)
    app.create_academy.execute(CreateAcademyCommand("demo", "Demo"))
    created = app.enrol_student.execute(enrol_command(1))

    # Una aplicación nueva (otro proceso) ve los mismos datos.
    reloaded = file_app(tmp_path).get_student.execute("demo", created.id)
    assert reloaded == created

    path = tmp_path / "academies" / "demo" / "students" / f"{created.id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["iban"] == "ES9121000418450200051332"


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_files_are_private(tmp_path: Path) -> None:
    app = file_app(tmp_path)
    app.create_academy.execute(CreateAcademyCommand("demo", "Demo"))
    created = app.enrol_student.execute(enrol_command(1))
    path = tmp_path / "academies" / "demo" / "students" / f"{created.id}.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_nothing_is_written_without_commit(tmp_path: Path) -> None:
    with FileUnitOfWork(tmp_path) as uow:
        uow.students.save(make_student())
        assert len(uow.students.list_by_academy("demo")) == 1  # visible dentro de la transacción
    with FileUnitOfWork(tmp_path) as uow:
        assert uow.students.list_by_academy("demo") == []


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "../demo", "x" * 32])
def test_path_traversal_is_not_possible(tmp_path: Path, bad_id: str) -> None:
    with FileUnitOfWork(tmp_path) as uow, pytest.raises(NotFoundError):
        uow.students.get("demo", bad_id)
    with FileUnitOfWork(tmp_path) as uow, pytest.raises(NotFoundError):
        uow.academies.get(bad_id)
