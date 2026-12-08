"""Esquemas de petición de la API (Pydantic).

Solo validan *forma* y tamaños razonables (protección frente a abusos). Las
reglas de negocio viven en el dominio y no se duplican aquí. Las respuestas usan
directamente las vistas (dataclasses) de ``application``.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from samacademy.application.dto import (
    AddressInput,
    CreateAcademyCommand,
    EnrolStudentCommand,
    GuardianInput,
    ScheduleInput,
)

ShortText = Annotated[str, Field(max_length=200)]
SlotId = Annotated[str, Field(max_length=20, examples=["MON-1600"])]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ScheduleChanges(_Request):
    """Campos omitidos o ``null`` = mantener el valor actual (o el valor por defecto al crear)."""

    opening_days: list[Annotated[str, Field(max_length=20)]] | None = Field(
        None, max_length=7, examples=[["MON", "TUE", "WED", "THU", "FRI"]]
    )
    opening_time: str | None = Field(None, max_length=5, examples=["16:00"])
    closing_time: str | None = Field(None, max_length=5, examples=["20:00"])
    session_duration_minutes: int | None = Field(None, examples=[60])
    sessions_per_week: int | None = Field(None, examples=[1])
    max_students_per_class: int | None = Field(None, examples=[10])

    def to_input(self) -> ScheduleInput:
        return ScheduleInput(**self.model_dump())


class CreateAcademyRequest(_Request):
    id: str = Field(max_length=40, examples=["valencia-centro"])
    name: ShortText = Field(examples=["SAM Valencia Centro"])
    schedule: ScheduleChanges | None = Field(None, description="Omitir = horario por defecto")

    def to_command(self) -> CreateAcademyCommand:
        schedule = self.schedule.to_input() if self.schedule else ScheduleInput()
        return CreateAcademyCommand(self.id, self.name, schedule)


class AddressRequest(_Request):
    street: ShortText = Field(examples=["Calle de Colón 12, 3º B"])
    postal_code: str = Field(max_length=12, examples=["46004"])
    city: ShortText = Field(examples=["Valencia"])
    province: ShortText = ""
    country: str = Field("ES", max_length=2, description="Código ISO 3166-1 alfa-2")


class GuardianRequest(_Request):
    full_name: ShortText = Field(examples=["María Pérez López"])
    relationship: str = Field(max_length=30, description="mother, father o legal_guardian", examples=["mother"])
    phone: str = Field(max_length=30, examples=["+34 600 111 222"])
    email: ShortText | None = None
    id_document: str | None = Field(None, max_length=20)
    is_account_holder: bool | None = Field(
        None, description="Titular de la cuenta. Si solo hay un tutor y se omite, se considera titular."
    )


class EnrolStudentRequest(_Request):
    first_name: ShortText = Field(examples=["Lucía"])
    last_name: ShortText = Field(examples=["García Pérez"])
    birth_date: str = Field(max_length=10, description="AAAA-MM-DD", examples=["2017-03-14"])
    level: ShortText | None = Field(None, examples=["Primaria 3"])
    address: AddressRequest
    guardians: list[GuardianRequest] = Field(max_length=5)
    iban: str = Field(max_length=42, examples=["ES91 2100 0418 4502 0005 1332"])
    slot_ids: list[SlotId] | None = Field(
        None, max_length=20, description="Franjas elegidas. Omitir o `null` = asignación automática."
    )

    def to_command(self, academy_id: str) -> EnrolStudentCommand:
        single = len(self.guardians) == 1
        return EnrolStudentCommand(
            academy_id=academy_id,
            first_name=self.first_name,
            last_name=self.last_name,
            birth_date=self.birth_date,
            level=self.level,
            address=AddressInput(**self.address.model_dump()),
            guardians=[
                GuardianInput(
                    full_name=g.full_name,
                    relationship=g.relationship,
                    phone=g.phone,
                    email=g.email,
                    id_document=g.id_document,
                    is_account_holder=single if g.is_account_holder is None else g.is_account_holder,
                )
                for g in self.guardians
            ],
            iban=self.iban,
            slot_ids=self.slot_ids,
        )


# ------------------------------------------------------------------ errores


class ErrorDetail(BaseModel):
    code: str = Field(
        description="unauthenticated, forbidden, not_found, class_full, conflict, validation_error, "
        "invalid_request o internal_error",
        examples=["class_full"],
    )
    message: str = Field(examples=["La clase de Lunes 16:00-17:00 está completa."])
    field: str | None = Field(None, description="Campo que ha provocado el error, si aplica")
    details: list[dict[str, Any]] | None = Field(None, description="Errores de formato (solo `invalid_request`)")


class ErrorResponse(BaseModel):
    error: ErrorDetail
