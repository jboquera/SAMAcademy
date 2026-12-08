"""DTOs de entrada (comandos) y salida (vistas).

Solo contienen tipos primitivos (str, int, bool, listas), de modo que cualquier
interfaz (CLI, API HTTP/JSON consumida por el frontend TypeScript) pueda
construirlos y serializarlos sin conocer el dominio.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Serializable:
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------- comandos


@dataclass(frozen=True, slots=True)
class ScheduleInput:
    """Cambios de configuración horaria. ``None`` = mantener el valor actual."""

    opening_days: Sequence[str] | None = None
    opening_time: str | None = None
    closing_time: str | None = None
    session_duration_minutes: int | None = None
    sessions_per_week: int | None = None
    max_students_per_class: int | None = None


@dataclass(frozen=True, slots=True)
class CreateAcademyCommand:
    academy_id: str
    name: str
    schedule: ScheduleInput = field(default_factory=ScheduleInput)


@dataclass(frozen=True, slots=True)
class UpdateScheduleCommand:
    academy_id: str
    schedule: ScheduleInput


@dataclass(frozen=True, slots=True)
class AddressInput:
    street: str
    postal_code: str
    city: str
    province: str = ""
    country: str = "ES"


@dataclass(frozen=True, slots=True)
class GuardianInput:
    full_name: str
    relationship: str
    phone: str
    email: str | None = None
    id_document: str | None = None
    is_account_holder: bool = False


@dataclass(frozen=True, slots=True)
class EnrolStudentCommand:
    academy_id: str
    first_name: str
    last_name: str
    birth_date: str  # ISO 8601: AAAA-MM-DD
    address: AddressInput
    guardians: Sequence[GuardianInput]
    iban: str
    slot_ids: Sequence[str] | None = None  # None = asignación automática
    level: str | None = None


# ------------------------------------------------------------------------ vistas


@dataclass(frozen=True, slots=True)
class ScheduleView(Serializable):
    opening_days: list[str]
    opening_time: str
    closing_time: str
    session_duration_minutes: int
    sessions_per_week: int
    max_students_per_class: int
    weekly_slots: int
    weekly_capacity: int


@dataclass(frozen=True, slots=True)
class AcademyView(Serializable):
    id: str
    name: str
    created_at: str
    schedule: ScheduleView
    active_students: int


@dataclass(frozen=True, slots=True)
class SlotView(Serializable):
    id: str
    weekday: str
    start: str
    end: str
    label: str
    enrolled: int
    capacity: int
    free: int


@dataclass(frozen=True, slots=True)
class AddressView(Serializable):
    street: str
    postal_code: str
    city: str
    province: str
    country: str


@dataclass(frozen=True, slots=True)
class GuardianView(Serializable):
    full_name: str
    relationship: str
    phone: str
    email: str | None
    id_document: str | None
    is_account_holder: bool


@dataclass(frozen=True, slots=True)
class StudentView(Serializable):
    id: str
    academy_id: str
    first_name: str
    last_name: str
    full_name: str
    birth_date: str
    age: int
    level: str | None
    status: str
    address: AddressView
    guardians: list[GuardianView]
    iban_masked: str  # El IBAN completo nunca sale de la capa de aplicación.
    slots: list[str]
    slot_labels: list[str]
    enrolled_at: str
