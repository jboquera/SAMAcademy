"""Conversión dominio <-> dict JSON, con versión de esquema.

``schema_version`` permite migrar los ficheros (o importarlos a una base de
datos) cuando el modelo evolucione.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from samacademy.application.security import ApiToken, Role
from samacademy.domain.academy import Academy
from samacademy.domain.iban import Iban
from samacademy.domain.schedule import ScheduleSettings, Weekday
from samacademy.domain.student import Address, Guardian, Relationship, Student, StudentStatus

SCHEMA_VERSION = 1


class SchemaError(Exception):
    """El fichero tiene una versión de esquema no soportada."""


def _check_version(data: dict[str, Any], kind: str) -> None:
    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise SchemaError(f"{kind}: versión de esquema {version!r} no soportada (se espera {SCHEMA_VERSION}).")


# ---------------------------------------------------------------- academia


def schedule_to_dict(s: ScheduleSettings) -> dict[str, Any]:
    return {
        "opening_days": [d.code for d in s.opening_days],
        "opening_time": f"{s.opening_time:%H:%M}",
        "closing_time": f"{s.closing_time:%H:%M}",
        "session_duration_minutes": s.session_duration_minutes,
        "sessions_per_week": s.sessions_per_week,
        "max_students_per_class": s.max_students_per_class,
    }


def schedule_from_dict(d: dict[str, Any]) -> ScheduleSettings:
    return ScheduleSettings(
        opening_days=tuple(Weekday.parse(code) for code in d["opening_days"]),
        opening_time=time.fromisoformat(d["opening_time"]),
        closing_time=time.fromisoformat(d["closing_time"]),
        session_duration_minutes=int(d["session_duration_minutes"]),
        sessions_per_week=int(d["sessions_per_week"]),
        max_students_per_class=int(d["max_students_per_class"]),
    )


def academy_to_dict(a: Academy) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "id": a.id,
        "name": a.name,
        "created_at": a.created_at.isoformat(),
        "schedule": schedule_to_dict(a.schedule),
    }


def academy_from_dict(d: dict[str, Any]) -> Academy:
    _check_version(d, "academia")
    return Academy(
        id=d["id"],
        name=d["name"],
        schedule=schedule_from_dict(d["schedule"]),
        created_at=datetime.fromisoformat(d["created_at"]),
    )


# ------------------------------------------------------------------ alumno


def student_to_dict(s: Student) -> dict[str, Any]:
    a = s.address
    return {
        "schema_version": SCHEMA_VERSION,
        "id": s.id,
        "academy_id": s.academy_id,
        "first_name": s.first_name,
        "last_name": s.last_name,
        "birth_date": s.birth_date.isoformat(),
        "level": s.level,
        "status": s.status.value,
        "address": {
            "street": a.street,
            "postal_code": a.postal_code,
            "city": a.city,
            "province": a.province,
            "country": a.country,
        },
        "guardians": [
            {
                "full_name": g.full_name,
                "relationship": g.relationship.value,
                "phone": g.phone,
                "email": g.email,
                "id_document": g.id_document,
                "is_account_holder": g.is_account_holder,
            }
            for g in s.guardians
        ],
        "iban": s.iban.value,
        "slot_ids": list(s.slot_ids),
        "enrolled_at": s.enrolled_at.isoformat(),
    }


def student_from_dict(d: dict[str, Any]) -> Student:
    _check_version(d, "alumno")
    return Student(
        id=d["id"],
        academy_id=d["academy_id"],
        first_name=d["first_name"],
        last_name=d["last_name"],
        birth_date=date.fromisoformat(d["birth_date"]),
        address=Address(**d["address"]),
        guardians=tuple(Guardian(**{**g, "relationship": Relationship(g["relationship"])}) for g in d["guardians"]),
        iban=Iban(d["iban"]),
        slot_ids=tuple(d["slot_ids"]),
        enrolled_at=datetime.fromisoformat(d["enrolled_at"]),
        level=d.get("level"),
        status=StudentStatus(d.get("status", StudentStatus.ACTIVE.value)),
    )


# ------------------------------------------------------------------- token


def token_to_dict(t: ApiToken) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "id": t.id,
        "name": t.name,
        "role": t.role.value,
        "academy_id": t.academy_id,
        "secret_hash": t.secret_hash,
        "created_at": t.created_at.isoformat(),
        "revoked_at": t.revoked_at.isoformat() if t.revoked_at else None,
    }


def token_from_dict(d: dict[str, Any]) -> ApiToken:
    _check_version(d, "token")
    return ApiToken(
        id=d["id"],
        name=d["name"],
        role=Role(d["role"]),
        secret_hash=d["secret_hash"],
        created_at=datetime.fromisoformat(d["created_at"]),
        academy_id=d.get("academy_id"),
        revoked_at=datetime.fromisoformat(d["revoked_at"]) if d.get("revoked_at") else None,
    )
