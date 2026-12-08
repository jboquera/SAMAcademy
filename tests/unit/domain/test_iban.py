import pytest

from samacademy.domain.errors import ValidationError
from samacademy.domain.iban import Iban


def test_parse_normalizes_spaces_and_case() -> None:
    iban = Iban.parse("es91 2100-0418 4502 0005 1332")
    assert iban.value == "ES9121000418450200051332"
    assert iban.formatted() == "ES91 2100 0418 4502 0005 1332"


def test_masked_hides_account_number() -> None:
    iban = Iban.parse("ES9121000418450200051332")
    assert iban.masked() == "ES91 **** **** 1332"
    assert "0418" not in str(iban) and "0418" not in repr(iban)


@pytest.mark.parametrize(
    "raw",
    [
        "ES9121000418450200051333",  # dígito de control incorrecto
        "ES91210004184502000513",  # longitud incorrecta para ES
        "1234",
        "",
    ],
)
def test_invalid_iban_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError):
        Iban.parse(raw)


def test_foreign_iban_is_accepted() -> None:
    assert Iban.parse("DE89 3704 0044 0532 0130 00").country == "DE"
