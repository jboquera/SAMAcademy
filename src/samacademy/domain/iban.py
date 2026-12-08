"""Value object IBAN, validado con el algoritmo ISO 13616 (mod 97)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from samacademy.domain.errors import ValidationError

# Longitudes oficiales de los países más probables. Para otros países se
# aplica solo la validación de formato y dígitos de control.
_IBAN_LENGTHS: dict[str, int] = {
    "AD": 24,
    "AT": 20,
    "BE": 16,
    "CH": 21,
    "DE": 22,
    "ES": 24,
    "FR": 27,
    "GB": 22,
    "IE": 22,
    "IT": 27,
    "LU": 20,
    "NL": 18,
    "PT": 25,
}
_IBAN_FORMAT = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}")
_SEPARATORS = re.compile(r"[\s\-.]")


@dataclass(frozen=True, slots=True)
class Iban:
    """IBAN normalizado (sin espacios, en mayúsculas) y válido."""

    value: str

    def __post_init__(self) -> None:
        _validate(self.value)

    @classmethod
    def parse(cls, raw: str) -> Iban:
        """Acepta el IBAN con espacios, guiones o en minúsculas."""
        return cls(_SEPARATORS.sub("", raw or "").upper())

    @property
    def country(self) -> str:
        return self.value[:2]

    def formatted(self) -> str:
        """``ES91 2100 0418 4502 0005 1332``."""
        return " ".join(self.value[i : i + 4] for i in range(0, len(self.value), 4))

    def masked(self) -> str:
        """Versión apta para listados: solo país, control y últimos 4 dígitos."""
        return f"{self.value[:4]} **** **** {self.value[-4:]}"

    def __str__(self) -> str:  # Evita volcar el IBAN completo en logs por accidente.
        return self.masked()

    def __repr__(self) -> str:
        return f"Iban({self.masked()!r})"


def _validate(value: str) -> None:
    if not _IBAN_FORMAT.fullmatch(value):
        raise ValidationError("El IBAN no tiene un formato válido.", "iban")
    expected = _IBAN_LENGTHS.get(value[:2])
    if expected is not None and len(value) != expected:
        raise ValidationError(
            f"Un IBAN de {value[:2]} debe tener {expected} caracteres (tiene {len(value)}).",
            "iban",
        )
    rearranged = value[4:] + value[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    if int(numeric) % 97 != 1:
        raise ValidationError("Los dígitos de control del IBAN no son correctos.", "iban")
