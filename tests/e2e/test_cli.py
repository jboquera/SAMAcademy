import io
import json
from pathlib import Path

import pytest

from samacademy.interfaces.cli.console import Console
from samacademy.interfaces.cli.main import EXIT_CANCELLED, EXIT_ERROR, EXIT_OK, main

EXAMPLE = Path(__file__).parents[2] / "examples" / "alumno.json"


class Run:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def __call__(self, *argv: str, answers: list[str] | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        feed = iter(answers or [])

        def fake_input(prompt: str) -> str:
            out.write(prompt)
            try:
                return next(feed)
            except StopIteration:
                raise EOFError from None

        code = main(["--data-dir", str(self.data_dir), *argv], Console(fake_input, out, err))
        return code, out.getvalue(), err.getvalue()


@pytest.fixture
def run(tmp_path: Path) -> Run:
    r = Run(tmp_path)
    assert r("academia", "crear", "--id", "valencia", "--nombre", "SAM Valencia", "--max-alumnos", "2")[0] == EXIT_OK
    return r


def test_enrol_from_json_and_list(run: Run) -> None:
    code, out, _ = run("--json", "alumno", "alta", "valencia", "--desde-json", str(EXAMPLE))
    assert code == EXIT_OK
    student = json.loads(out)
    assert student["slots"] == ["MON-1600"]
    assert student["iban_masked"] == "ES91 **** **** 1332"
    assert "iban" not in student

    code, out, _ = run("alumno", "listar", "valencia")
    assert code == EXIT_OK and "Lucía García Pérez" in out and "Lunes 16:00-17:00" in out


def test_full_class_returns_error(run: Run, tmp_path: Path) -> None:
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    for i in range(3):
        data["first_name"] = f"Alumno{i}"
        path = tmp_path / f"a{i}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        code, _, err = run("alumno", "alta", "valencia", "--desde-json", str(path))
    assert code == EXIT_ERROR
    assert "completa" in err

    code, out, _ = run("--json", "horario", "valencia", "--disponibles")
    assert "MON-1600" not in {s["id"] for s in json.loads(out)}


def test_franjas_flag_overrides_json(run: Run) -> None:
    code, out, _ = run("--json", "alumno", "alta", "valencia", "--desde-json", str(EXAMPLE), "--franjas", "THU-1800")
    assert code == EXIT_OK
    assert json.loads(out)["slots"] == ["THU-1800"]


def test_interactive_wizard(run: Run) -> None:
    answers = [
        "Pablo",
        "Martín Soler",
        "2030-01-01",
        "2018-09-02",
        "",  # fecha futura -> se repite la pregunta
        "Av. del Puerto 5",
        "",
        "460",
        "46011",
        "Valencia",
        "",  # CP inválido -> se repite
        "2",
        "Carlos Martín",
        "12",
        "600 999 888",
        "",
        "",  # teléfono inválido -> se repite
        "s",
        "1",
        "Elena Soler",
        "611 222 333",
        "elena@example.com",
        "",
        "2",  # titular: Elena
        "ES00 1111",
        "ES91 2100 0418 4502 0005 1332",  # IBAN inválido -> se repite
        "2",  # segunda franja disponible
        "s",
    ]
    code, out, err = run("alumno", "alta", "valencia", answers=answers)
    assert code == EXIT_OK, err
    assert "✓ Alumno dado de alta." in out
    assert "Lunes 17:00-18:00" in out
    assert "Elena Soler · 611222333 · elena@example.com · titular de la cuenta" in out
    assert out.count("✗") == 4


def test_wizard_cancel_saves_nothing(run: Run) -> None:
    code, _, _ = run("alumno", "alta", "valencia", answers=["Pablo"])  # EOF a mitad
    assert code == EXIT_CANCELLED
    assert "no tiene alumnos" in run("alumno", "listar", "valencia")[1]


def test_configure_academy(run: Run) -> None:
    code, out, _ = run("--json", "academia", "configurar", "valencia", "--dias", "lun,mie,vie", "--cierre", "21:00")
    assert code == EXIT_OK
    schedule = json.loads(out)["schedule"]
    assert schedule["opening_days"] == ["Lunes", "Miércoles", "Viernes"]
    assert schedule["weekly_slots"] == 15


def test_unknown_academy(run: Run) -> None:
    code, _, err = run("horario", "no-existe")
    assert code == EXIT_ERROR and "No existe la academia" in err


def test_token_lifecycle(run: Run) -> None:
    code, out, _ = run(
        "--json", "token", "crear", "--nombre", "Frontend Valencia", "--rol", "franquiciado", "--academia", "valencia"
    )
    assert code == EXIT_OK
    issued = json.loads(out)
    assert issued["token"].startswith("sam_")
    token_id = issued["details"]["id"]

    code, out, _ = run("token", "listar")
    assert code == EXIT_OK and "Frontend Valencia" in out and "activo" in out
    assert issued["token"] not in out

    assert run("token", "revocar", token_id)[0] == EXIT_OK
    assert "revocado" in run("token", "listar")[1]


def test_franchisee_token_requires_academy(run: Run) -> None:
    code, _, err = run("token", "crear", "--nombre", "X", "--rol", "franquiciado")
    assert code == EXIT_ERROR and "academia" in err
