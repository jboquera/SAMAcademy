"""Configuración horaria de una academia y franjas (clases) semanales.

Una *franja* (``TimeSlot``) es una clase recurrente cada semana: un día y una
hora de inicio. Las franjas se derivan de ``ScheduleSettings``, que es
configurable por academia.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import IntEnum

from samacademy.domain.errors import ValidationError
from samacademy.domain.text import fold

MIN_SESSION_MINUTES = 15
MAX_SESSION_MINUTES = 240
MAX_STUDENTS_PER_CLASS_LIMIT = 100


class Weekday(IntEnum):
    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5
    SUNDAY = 6

    @property
    def code(self) -> str:
        """Código estable usado en identificadores y persistencia (``MON``)."""
        return _CODES[self.value]

    @property
    def label(self) -> str:
        """Nombre para mostrar (``Lunes``)."""
        return _LABELS[self.value]

    @classmethod
    def parse(cls, raw: str) -> Weekday:
        """Acepta ``MON``, ``LUN``, ``lunes``, ``Miércoles``, ``monday``..."""
        try:
            return _ALIASES[fold(raw)]
        except KeyError:
            raise ValidationError(f"Día de la semana no reconocido: {raw!r}.", "opening_days") from None


_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_LABELS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
_ENGLISH = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


_ALIASES: dict[str, Weekday] = {}
for _day in Weekday:
    for _alias in (_CODES[_day], _LABELS[_day], _LABELS[_day][:3], _ENGLISH[_day]):
        _ALIASES[fold(_alias)] = _day


WORKDAYS: tuple[Weekday, ...] = (
    Weekday.MONDAY,
    Weekday.TUESDAY,
    Weekday.WEDNESDAY,
    Weekday.THURSDAY,
    Weekday.FRIDAY,
)


def parse_time(raw: str, field_name: str = "time") -> time:
    """Acepta ``16:00``, ``16.00`` o ``16``."""
    text = (raw or "").strip().replace(".", ":")
    if text.isdigit():
        text = f"{text}:00"
    try:
        return time.fromisoformat(text if len(text) > 4 else f"0{text}")
    except ValueError:
        raise ValidationError(f"Hora no válida: {raw!r} (formato HH:MM).", field_name) from None


def _shift(t: time, minutes: int) -> datetime:
    return datetime.combine(date(2000, 1, 1), t) + timedelta(minutes=minutes)


@dataclass(frozen=True, slots=True, order=True)
class TimeSlot:
    """Clase semanal recurrente."""

    weekday: Weekday
    start: time
    duration_minutes: int

    @property
    def id(self) -> str:
        """Identificador estable: ``MON-1600``."""
        return f"{self.weekday.code}-{self.start:%H%M}"

    @property
    def end(self) -> time:
        return _shift(self.start, self.duration_minutes).time()

    @property
    def label(self) -> str:
        return f"{self.weekday.label} {self.start:%H:%M}-{self.end:%H:%M}"


@dataclass(frozen=True, slots=True)
class ScheduleSettings:
    """Reglas horarias configurables por academia.

    Los valores por defecto son los de la academia de referencia: de lunes a
    viernes de 16:00 a 20:00, sesiones de 1 hora, 1 sesión por semana y como
    máximo 10 alumnos por clase.
    """

    opening_days: tuple[Weekday, ...] = WORKDAYS
    opening_time: time = time(16, 0)
    closing_time: time = time(20, 0)
    session_duration_minutes: int = 60
    sessions_per_week: int = 1
    max_students_per_class: int = 10
    _slots: tuple[TimeSlot, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        days = tuple(sorted({Weekday(d) for d in self.opening_days}))
        if not days:
            raise ValidationError("La academia debe abrir al menos un día.", "opening_days")
        object.__setattr__(self, "opening_days", days)

        if self.opening_time >= self.closing_time:
            raise ValidationError("La hora de apertura debe ser anterior a la de cierre.", "opening_time")
        if not MIN_SESSION_MINUTES <= self.session_duration_minutes <= MAX_SESSION_MINUTES:
            raise ValidationError(
                f"La duración de la sesión debe estar entre {MIN_SESSION_MINUTES} y {MAX_SESSION_MINUTES} minutos.",
                "session_duration_minutes",
            )
        if not 1 <= self.max_students_per_class <= MAX_STUDENTS_PER_CLASS_LIMIT:
            raise ValidationError(
                f"El máximo de alumnos por clase debe estar entre 1 y {MAX_STUDENTS_PER_CLASS_LIMIT}.",
                "max_students_per_class",
            )

        slots = self._build_slots()
        if not slots:
            raise ValidationError("Con ese horario no cabe ninguna sesión completa.", "session_duration_minutes")
        object.__setattr__(self, "_slots", slots)

        if not 1 <= self.sessions_per_week <= len(slots):
            raise ValidationError(f"Las sesiones por semana deben estar entre 1 y {len(slots)}.", "sessions_per_week")

    def _build_slots(self) -> tuple[TimeSlot, ...]:
        closing = _shift(self.closing_time, 0)
        slots: list[TimeSlot] = []
        for day in self.opening_days:
            start = _shift(self.opening_time, 0)
            while start + timedelta(minutes=self.session_duration_minutes) <= closing:
                slots.append(TimeSlot(day, start.time(), self.session_duration_minutes))
                start += timedelta(minutes=self.session_duration_minutes)
        return tuple(slots)

    @property
    def slots(self) -> tuple[TimeSlot, ...]:
        """Todas las franjas semanales, en orden cronológico."""
        return self._slots

    @property
    def weekly_minutes_per_student(self) -> int:
        return self.session_duration_minutes * self.sessions_per_week

    def find_slot(self, slot_id: str) -> TimeSlot | None:
        wanted = (slot_id or "").strip().upper()
        return next((s for s in self._slots if s.id == wanted), None)
