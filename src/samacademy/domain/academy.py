"""Academia: el *tenant* del sistema SaaS.

Cada franquicia es una academia con su propia configuración horaria. Todos los
datos (alumnos, clases...) cuelgan de una academia.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime

from samacademy.domain.errors import ValidationError
from samacademy.domain.schedule import ScheduleSettings

# Identificador legible y seguro para rutas/URLs: ``valencia-centro``.
_ACADEMY_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


def normalize_academy_id(raw: str) -> str:
    value = (raw or "").strip().lower()
    if not _ACADEMY_ID.fullmatch(value):
        raise ValidationError(
            "El identificador de academia solo admite minúsculas, números y guiones "
            "(máx. 40 caracteres, p. ej. 'valencia-centro').",
            "academy_id",
        )
    return value


@dataclass(frozen=True, slots=True)
class Academy:
    id: str
    name: str
    schedule: ScheduleSettings
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", normalize_academy_id(self.id))
        name = (self.name or "").strip()
        if not name:
            raise ValidationError("El nombre de la academia es obligatorio.", "name")
        object.__setattr__(self, "name", name)

    def with_schedule(self, schedule: ScheduleSettings) -> Academy:
        return replace(self, schedule=schedule)
