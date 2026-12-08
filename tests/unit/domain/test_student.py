from dataclasses import replace
from datetime import date

import pytest

from samacademy.domain.errors import ValidationError
from samacademy.domain.student import Address, Guardian, Relationship, age_on
from tests.conftest import make_student


def test_valid_student() -> None:
    student = make_student()
    assert student.full_name == "Alumno1 Prueba"
    assert student.account_holder.full_name == "Ana Prueba"
    assert student.age(date(2026, 12, 8)) == 10


def test_age_before_and_after_birthday() -> None:
    assert age_on(date(2016, 5, 10), date(2026, 5, 9)) == 9
    assert age_on(date(2016, 5, 10), date(2026, 5, 10)) == 10


def test_requires_one_or_two_guardians() -> None:
    student = make_student()
    holder = student.guardians[0]
    other = Guardian("Luis Prueba", Relationship.FATHER, "600333444")
    with pytest.raises(ValidationError):
        replace(student, guardians=())
    with pytest.raises(ValidationError):
        replace(student, guardians=(holder, other, other))
    assert len(replace(student, guardians=(holder, other)).guardians) == 2


def test_exactly_one_account_holder() -> None:
    student = make_student()
    no_holder = Guardian("Luis Prueba", Relationship.FATHER, "600333444")
    with pytest.raises(ValidationError):
        replace(student, guardians=(no_holder,))
    with pytest.raises(ValidationError):
        replace(student, guardians=(student.guardians[0], replace(no_holder, is_account_holder=True)))


def test_birth_date_cannot_be_in_the_future() -> None:
    with pytest.raises(ValidationError):
        replace(make_student(), birth_date=date(2030, 1, 1))


def test_birth_date_must_be_plausible() -> None:
    # Alta el 2026-12-08: 99 años es el máximo admitido, 100 se rechaza.
    assert replace(make_student(), birth_date=date(1927, 12, 8)).birth_date == date(1927, 12, 8)
    # La víspera de cumplir 100 años todavía tiene 99.
    assert replace(make_student(), birth_date=date(1926, 12, 9)).birth_date == date(1926, 12, 9)
    with pytest.raises(ValidationError, match="plausible"):
        replace(make_student(), birth_date=date(1926, 12, 8))


def test_duplicated_slots_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_student(("MON-1600", "mon-1600"))


def test_guardian_normalizes_contact_data() -> None:
    g = Guardian(" Ana ", Relationship.MOTHER, "+34 600-111.222", email=" Ana@Example.COM ", id_document="12345678z")
    assert (g.full_name, g.phone, g.email, g.id_document) == ("Ana", "+34600111222", "ana@example.com", "12345678Z")


@pytest.mark.parametrize("phone", ["123", "abcdefghij", ""])
def test_guardian_invalid_phone(phone: str) -> None:
    with pytest.raises(ValidationError):
        Guardian("Ana", Relationship.MOTHER, phone)


@pytest.mark.parametrize("email", ["ana", "ana@example", "ana@@example.com", "ana @example.com"])
def test_guardian_invalid_email(email: str) -> None:
    with pytest.raises(ValidationError, match="email"):
        Guardian("Ana", Relationship.MOTHER, "600111222", email=email)


def test_spanish_postal_code_must_have_5_digits() -> None:
    with pytest.raises(ValidationError):
        Address("Calle Mayor 1", "4600", "Valencia")
    assert Address("10 Downing St", "SW1A 2AA", "London", country="gb").country == "GB"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Madre", Relationship.MOTHER), ("padre", Relationship.FATHER), ("tutor legal", Relationship.LEGAL_GUARDIAN)],
)
def test_relationship_parse(raw: str, expected: Relationship) -> None:
    assert Relationship.parse(raw) is expected
