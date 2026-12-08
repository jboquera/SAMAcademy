import pytest

from samacademy.application.dto import CreateAcademyCommand, ScheduleInput, UpdateScheduleCommand
from samacademy.bootstrap import Application
from samacademy.domain.errors import CapacityError, ConflictError, NotFoundError, ValidationError
from tests.conftest import enrol_command


def create(app: Application, **schedule) -> None:
    app.create_academy.execute(CreateAcademyCommand("demo", "Academia Demo", ScheduleInput(**schedule)))


def test_create_academy_with_custom_schedule(app: Application) -> None:
    create(app, opening_days=["LUN", "MIE"], closing_time="19:00", max_students_per_class=8)
    view = app.get_academy.execute("demo")
    assert view.schedule.opening_days == ["Lunes", "Miércoles"]
    assert view.schedule.weekly_slots == 6
    assert view.schedule.max_students_per_class == 8


def test_academy_ids_are_unique(app: Application) -> None:
    create(app)
    with pytest.raises(ConflictError):
        create(app)


def test_enrol_student_with_chosen_slot(app: Application) -> None:
    create(app)
    view = app.enrol_student.execute(enrol_command(slot_ids=["wed-1800"]))
    assert view.slots == ["WED-1800"]
    assert view.slot_labels == ["Miércoles 18:00-19:00"]
    assert view.iban_masked == "ES91 **** **** 1332"
    assert view.age == 10
    assert app.get_student.execute("demo", view.id).full_name == "Alumno1 Prueba"


def test_enrol_student_auto_assigns_first_free_slot(app: Application) -> None:
    create(app, max_students_per_class=2)
    slots = [app.enrol_student.execute(enrol_command(n)).slots[0] for n in range(1, 4)]
    assert slots == ["MON-1600", "MON-1600", "MON-1700"]


def test_class_cannot_exceed_capacity(app: Application) -> None:
    create(app)
    for n in range(10):
        app.enrol_student.execute(enrol_command(n, slot_ids=["MON-1600"]))
    with pytest.raises(CapacityError):
        app.enrol_student.execute(enrol_command(99, slot_ids=["MON-1600"]))
    assert len(app.list_students.execute("demo")) == 10
    mon = next(s for s in app.list_slots.execute("demo") if s.id == "MON-1600")
    assert (mon.enrolled, mon.free) == (10, 0)
    assert "MON-1600" not in {s.id for s in app.list_slots.execute("demo", only_available=True)}


def test_duplicate_student_is_rejected(app: Application) -> None:
    create(app)
    app.enrol_student.execute(enrol_command(1))
    with pytest.raises(ConflictError):
        app.enrol_student.execute(enrol_command(1))


def test_invalid_data_is_not_persisted(app: Application) -> None:
    create(app)
    bad = enrol_command(1)
    with pytest.raises(ValidationError):
        app.enrol_student.execute(type(bad)(**{**_fields(bad), "iban": "ES0000"}))
    assert app.list_students.execute("demo") == []


def test_unknown_academy(app: Application) -> None:
    with pytest.raises(NotFoundError):
        app.enrol_student.execute(enrol_command(academy_id="no-existe"))


def test_students_are_isolated_per_academy(app: Application) -> None:
    create(app)
    app.create_academy.execute(CreateAcademyCommand("otra", "Otra Academia"))
    app.enrol_student.execute(enrol_command(1))
    assert app.list_students.execute("otra") == []


def test_schedule_update_is_blocked_if_it_breaks_enrolments(app: Application) -> None:
    create(app)
    app.enrol_student.execute(enrol_command(1, slot_ids=["FRI-1900"]))
    with pytest.raises(ConflictError, match="FRI-1900"):
        app.update_schedule.execute(UpdateScheduleCommand("demo", ScheduleInput(closing_time="19:00")))
    view = app.update_schedule.execute(UpdateScheduleCommand("demo", ScheduleInput(closing_time="21:00")))
    assert view.schedule.closing_time == "21:00"
    assert view.schedule.weekly_slots == 25


def _fields(obj):  # type: ignore[no-untyped-def]
    return {name: getattr(obj, name) for name in obj.__dataclass_fields__}
