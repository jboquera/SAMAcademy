"""Alumno y sus datos asociados (dirección, tutores legales, domiciliación)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from samacademy.domain.errors import ValidationError
from samacademy.domain.iban import Iban
from samacademy.domain.text import fold

MAX_GUARDIANS = 2
MAX_AGE = 99

_PHONE = re.compile(r"\+?\d{9,15}")
_PHONE_SEPARATORS = re.compile(r"[\s\-.()]")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_COUNTRY = re.compile(r"[A-Z]{2}")
_ES_POSTAL_CODE = re.compile(r"\d{5}")


def _required(value: str | None, field: str, label: str) -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{label} es obligatorio.", field)
    return text


def _optional(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


# --- Normalizadores reutilizables (también los usa la CLI para validar campo a campo) ---


def normalize_phone(raw: str) -> str:
    phone = _PHONE_SEPARATORS.sub("", raw or "")
    if not _PHONE.fullmatch(phone):
        raise ValidationError("El teléfono debe tener entre 9 y 15 dígitos (puede empezar por +).", "phone")
    return phone


def normalize_email(raw: str | None) -> str | None:
    email = _optional(raw)
    if email is None:
        return None
    email = email.lower()
    if not _EMAIL.fullmatch(email):
        raise ValidationError("El email no tiene un formato válido.", "email")
    return email


def normalize_country(raw: str) -> str:
    country = (raw or "").strip().upper()
    if not _COUNTRY.fullmatch(country):
        raise ValidationError("El país debe ser un código ISO de 2 letras (p. ej. ES).", "country")
    return country


def normalize_postal_code(raw: str, country: str = "ES") -> str:
    code = _required(raw, "postal_code", "El código postal").upper()
    if country == "ES" and not _ES_POSTAL_CODE.fullmatch(code):
        raise ValidationError("El código postal español debe tener 5 dígitos.", "postal_code")
    return code


def parse_birth_date(raw: str) -> date:
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        raise ValidationError("Fecha no válida (formato AAAA-MM-DD).", "birth_date") from None


def age_on(birth_date: date, today: date) -> int:
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


# --- Value objects ---


class Relationship(StrEnum):
    MOTHER = "mother"
    FATHER = "father"
    LEGAL_GUARDIAN = "legal_guardian"

    @property
    def label(self) -> str:
        return {"mother": "Madre", "father": "Padre", "legal_guardian": "Tutor/a legal"}[self.value]

    @classmethod
    def parse(cls, raw: str) -> Relationship:
        key = fold(raw).replace("_", " ")
        aliases = {
            "mother": cls.MOTHER,
            "madre": cls.MOTHER,
            "father": cls.FATHER,
            "padre": cls.FATHER,
            "legal guardian": cls.LEGAL_GUARDIAN,
            "tutor": cls.LEGAL_GUARDIAN,
            "tutora": cls.LEGAL_GUARDIAN,
            "tutor legal": cls.LEGAL_GUARDIAN,
            "tutora legal": cls.LEGAL_GUARDIAN,
            "tutor/a legal": cls.LEGAL_GUARDIAN,
        }
        try:
            return aliases[key]
        except KeyError:
            raise ValidationError(
                f"Parentesco no reconocido: {raw!r} (madre, padre o tutor legal).", "relationship"
            ) from None


class StudentStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


@dataclass(frozen=True, slots=True)
class Address:
    street: str
    postal_code: str
    city: str
    province: str = ""
    country: str = "ES"

    def __post_init__(self) -> None:
        country = normalize_country(self.country)
        object.__setattr__(self, "country", country)
        object.__setattr__(self, "street", _required(self.street, "street", "La dirección"))
        object.__setattr__(self, "city", _required(self.city, "city", "La localidad"))
        object.__setattr__(self, "province", (self.province or "").strip())
        object.__setattr__(self, "postal_code", normalize_postal_code(self.postal_code, country))

    def one_line(self) -> str:
        parts = [self.street, f"{self.postal_code} {self.city}", self.province, self.country]
        return ", ".join(p for p in parts if p)


@dataclass(frozen=True, slots=True)
class Guardian:
    """Tutor legal del alumno (madre, padre o tutor/a)."""

    full_name: str
    relationship: Relationship
    phone: str
    email: str | None = None
    id_document: str | None = None
    is_account_holder: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "full_name", _required(self.full_name, "full_name", "El nombre del tutor"))
        object.__setattr__(self, "relationship", Relationship(self.relationship))
        object.__setattr__(self, "phone", normalize_phone(self.phone))
        object.__setattr__(self, "email", normalize_email(self.email))
        doc = _optional(self.id_document)
        object.__setattr__(self, "id_document", doc.upper() if doc else None)


@dataclass(frozen=True, slots=True)
class Student:
    """Alumno matriculado en una academia.

    ``slot_ids`` son las franjas semanales asignadas. La comprobación de plazas
    no es responsabilidad del alumno sino del ``Timetable`` (necesita ver al
    resto de alumnos).
    """

    id: str
    academy_id: str
    first_name: str
    last_name: str
    birth_date: date
    address: Address
    guardians: tuple[Guardian, ...]
    iban: Iban
    slot_ids: tuple[str, ...]
    enrolled_at: datetime
    level: str | None = None
    status: StudentStatus = StudentStatus.ACTIVE

    def __post_init__(self) -> None:
        object.__setattr__(self, "first_name", _required(self.first_name, "first_name", "El nombre"))
        object.__setattr__(self, "last_name", _required(self.last_name, "last_name", "Los apellidos"))
        object.__setattr__(self, "level", _optional(self.level))
        object.__setattr__(self, "status", StudentStatus(self.status))
        self._validate_birth_date()
        self._validate_guardians()
        slot_ids = tuple(s.strip().upper() for s in self.slot_ids)
        if not slot_ids:
            raise ValidationError("El alumno debe tener al menos una franja horaria.", "slot_ids")
        if len(set(slot_ids)) != len(slot_ids):
            raise ValidationError("No se puede asignar la misma franja dos veces.", "slot_ids")
        object.__setattr__(self, "slot_ids", slot_ids)

    def _validate_birth_date(self) -> None:
        enrolled_on = self.enrolled_at.date()
        if self.birth_date > enrolled_on:
            raise ValidationError("La fecha de nacimiento no puede ser futura.", "birth_date")
        if age_on(self.birth_date, enrolled_on) > MAX_AGE:
            raise ValidationError("La fecha de nacimiento no es plausible.", "birth_date")

    def _validate_guardians(self) -> None:
        guardians = tuple(self.guardians)
        if not 1 <= len(guardians) <= MAX_GUARDIANS:
            raise ValidationError(f"El alumno debe tener entre 1 y {MAX_GUARDIANS} tutores legales.", "guardians")
        holders = [g for g in guardians if g.is_account_holder]
        if len(holders) != 1:
            raise ValidationError("Exactamente un tutor debe ser el titular de la cuenta bancaria.", "guardians")
        object.__setattr__(self, "guardians", guardians)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def account_holder(self) -> Guardian:
        return next(g for g in self.guardians if g.is_account_holder)

    @property
    def is_active(self) -> bool:
        return self.status is StudentStatus.ACTIVE

    def age(self, today: date) -> int:
        return age_on(self.birth_date, today)
