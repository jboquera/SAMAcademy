"""Servicio de dominio: ocupación de las franjas y asignación de plazas."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from samacademy.domain.errors import CapacityError, ValidationError
from samacademy.domain.schedule import ScheduleSettings, TimeSlot
from samacademy.domain.student import Student


@dataclass(frozen=True, slots=True)
class SlotOccupancy:
    slot: TimeSlot
    enrolled: int
    capacity: int

    @property
    def free(self) -> int:
        return max(self.capacity - self.enrolled, 0)

    @property
    def is_full(self) -> bool:
        return self.free == 0


class Timetable:
    """Vista de la ocupación semanal de una academia.

    Encapsula las reglas de asignación: número de sesiones por alumno y
    capacidad máxima por clase.
    """

    def __init__(self, settings: ScheduleSettings, students: Iterable[Student]) -> None:
        self._settings = settings
        self._enrolled = Counter(slot_id for student in students if student.is_active for slot_id in student.slot_ids)

    def occupancy(self) -> list[SlotOccupancy]:
        capacity = self._settings.max_students_per_class
        return [SlotOccupancy(s, self._enrolled.get(s.id, 0), capacity) for s in self._settings.slots]

    def available(self) -> list[SlotOccupancy]:
        return [o for o in self.occupancy() if not o.is_full]

    def reserve(self, slot_ids: Sequence[str]) -> tuple[str, ...]:
        """Valida una selección de franjas y la devuelve normalizada y ordenada."""
        needed = self._settings.sessions_per_week
        wanted = [(s or "").strip().upper() for s in slot_ids]
        if len(wanted) != needed:
            raise ValidationError(
                f"Cada alumno debe tener exactamente {needed} franja(s) semanal(es); se han indicado {len(wanted)}.",
                "slot_ids",
            )
        if len(set(wanted)) != len(wanted):
            raise ValidationError("No se puede elegir la misma franja dos veces.", "slot_ids")

        by_id = {o.slot.id: o for o in self.occupancy()}
        for slot_id in wanted:
            occupancy = by_id.get(slot_id)
            if occupancy is None:
                raise ValidationError(f"La franja {slot_id} no existe en el horario de la academia.", "slot_ids")
            if occupancy.is_full:
                raise CapacityError(f"La clase de {occupancy.slot.label} está completa.")
        return tuple(sorted(wanted, key=lambda sid: by_id[sid].slot))

    def suggest(self) -> tuple[str, ...]:
        """Primeras franjas libres en orden cronológico, en días distintos si es posible."""
        needed = self._settings.sessions_per_week
        available = self.available()
        chosen: list[SlotOccupancy] = []
        used_days: set[int] = set()
        for occupancy in available:
            if len(chosen) == needed:
                break
            if occupancy.slot.weekday not in used_days:
                chosen.append(occupancy)
                used_days.add(occupancy.slot.weekday)
        for occupancy in available:
            if len(chosen) == needed:
                break
            if occupancy not in chosen:
                chosen.append(occupancy)
        if len(chosen) < needed:
            raise CapacityError("No quedan plazas libres suficientes en el horario de la academia.")
        return tuple(o.slot.id for o in sorted(chosen, key=lambda o: o.slot))


def schedule_change_conflicts(new_settings: ScheduleSettings, students: Iterable[Student]) -> list[str]:
    """Problemas que causaría aplicar ``new_settings`` a los alumnos actuales.

    Lista vacía = el cambio es seguro.
    """
    active = [s for s in students if s.is_active]
    problems: list[str] = []

    wrong_count = [s for s in active if len(s.slot_ids) != new_settings.sessions_per_week]
    if wrong_count:
        problems.append(
            f"{len(wrong_count)} alumno(s) tienen un número de sesiones semanales distinto de "
            f"{new_settings.sessions_per_week}."
        )

    valid_ids = {slot.id for slot in new_settings.slots}
    orphan = Counter(sid for s in active for sid in s.slot_ids if sid not in valid_ids)
    for slot_id, count in sorted(orphan.items()):
        problems.append(f"La franja {slot_id} desaparecería y tiene {count} alumno(s).")

    for occupancy in Timetable(new_settings, active).occupancy():
        if occupancy.enrolled > occupancy.capacity:
            problems.append(
                f"{occupancy.slot.label} tiene {occupancy.enrolled} alumnos y el nuevo máximo es {occupancy.capacity}."
            )
    return problems
