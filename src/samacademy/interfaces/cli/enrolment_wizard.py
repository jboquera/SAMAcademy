"""Asistente interactivo de alta de alumno.

Valida cada campo al introducirlo reutilizando los normalizadores del dominio,
de modo que el usuario corrige errores en el momento. La validación definitiva
la vuelve a hacer el caso de uso.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date

from samacademy.application.dto import (
    AddressInput,
    EnrolStudentCommand,
    GuardianInput,
    SlotView,
)
from samacademy.domain.errors import ValidationError
from samacademy.domain.iban import Iban
from samacademy.domain.student import (
    MAX_GUARDIANS,
    Relationship,
    normalize_country,
    normalize_email,
    normalize_phone,
    normalize_postal_code,
    parse_birth_date,
)
from samacademy.interfaces.cli.console import Console, table

AUTO = "auto"


def _birth_date(today: date) -> Callable[[str], str]:
    def parse(raw: str) -> str:
        value = parse_birth_date(raw)
        if value > today:
            raise ValidationError("La fecha de nacimiento no puede ser futura.")
        return value.isoformat()

    return parse


def _ask_guardian(console: Console, number: int) -> GuardianInput:
    console.title(f"Tutor legal {number}")
    relationship = console.choose("Parentesco", [(r.value, r.label) for r in Relationship])
    return GuardianInput(
        full_name=console.ask("Nombre y apellidos"),
        relationship=relationship,
        phone=console.ask("Teléfono", normalize_phone),
        email=console.ask_optional("Email", normalize_email),
        id_document=console.ask_optional("DNI/NIE"),
    )


def parse_slot_selection(raw: str, available: Sequence[SlotView], needed: int) -> list[str] | None:
    """``'a'``/``'auto'`` -> ``None`` (asignación automática); ``'1,3'`` -> IDs."""
    text = raw.strip().lower()
    if text in {"a", AUTO}:
        return None
    parts = [p.strip() for p in text.replace(" ", ",").split(",") if p.strip()]
    if not all(p.isdigit() and 1 <= int(p) <= len(available) for p in parts):
        raise ValidationError(f"Indica números entre 1 y {len(available)}, o 'A' para automático.")
    if len(set(parts)) != len(parts):
        raise ValidationError("No repitas franjas.")
    if len(parts) != needed:
        raise ValidationError(f"Debes elegir exactamente {needed} franja(s).")
    return [available[int(p) - 1].id for p in parts]


def run_enrolment_wizard(
    console: Console,
    academy_id: str,
    academy_name: str,
    available: Sequence[SlotView],
    sessions_per_week: int,
    today: date,
) -> EnrolStudentCommand | None:
    """Recoge los datos del alumno. Devuelve ``None`` si el usuario cancela."""
    console.say(f"Alta de alumno en «{academy_name}» ({academy_id})")

    console.title("Alumno")
    first_name = console.ask("Nombre")
    last_name = console.ask("Apellidos")
    birth_date = console.ask("Fecha de nacimiento (AAAA-MM-DD)", _birth_date(today))
    level = console.ask_optional("Nivel / curso (p. ej. Primaria 3)")

    console.title("Dirección")
    street = console.ask("Calle, número, piso")
    country = console.ask("País (código ISO)", normalize_country, default="ES")
    postal_code = console.ask("Código postal", lambda raw: normalize_postal_code(raw, country))
    city = console.ask("Localidad")
    province = console.ask_optional("Provincia") or ""

    guardians = [_ask_guardian(console, 1)]
    while len(guardians) < MAX_GUARDIANS and console.confirm("¿Añadir otro tutor legal?"):
        guardians.append(_ask_guardian(console, len(guardians) + 1))

    console.title("Domiciliación bancaria")
    holder = 0
    if len(guardians) > 1:
        holder = console.choose(
            "Titular de la cuenta",
            [(i, f"{g.full_name} ({Relationship(g.relationship).label})") for i, g in enumerate(guardians)],
        )
    guardians = [replace(g, is_account_holder=(i == holder)) for i, g in enumerate(guardians)]
    iban = console.ask("IBAN", lambda raw: Iban.parse(raw).value)

    console.title("Horario")
    console.say(
        table(
            ["#", "Franja", "Ocupación", "Libres"],
            [(i, s.label, f"{s.enrolled}/{s.capacity}", s.free) for i, s in enumerate(available, start=1)],
        )
    )
    selection: list[str] | str = console.ask(
        f"Elige {sessions_per_week} franja(s) por número (separadas por comas) o 'A' para asignar automáticamente",
        lambda raw: parse_slot_selection(raw, available, sessions_per_week) or AUTO,
    )

    command = EnrolStudentCommand(
        academy_id=academy_id,
        first_name=first_name,
        last_name=last_name,
        birth_date=birth_date,
        level=level,
        address=AddressInput(street, postal_code, city, province, country),
        guardians=guardians,
        iban=iban,
        slot_ids=None if selection == AUTO else list(selection),
    )

    _print_summary(console, command, available)
    return command if console.confirm("¿Confirmar el alta?", default=True) else None


def _print_summary(console: Console, c: EnrolStudentCommand, available: Sequence[SlotView]) -> None:
    labels = {s.id: s.label for s in available}
    console.title("Resumen")
    console.say(f"Alumno:     {c.first_name} {c.last_name} (nacido/a el {c.birth_date})")
    if c.level:
        console.say(f"Nivel:      {c.level}")
    a = c.address
    province = f", {a.province}" if a.province else ""
    console.say(f"Dirección:  {a.street}, {a.postal_code} {a.city}{province} ({a.country})")
    for g in c.guardians:
        holder = " · titular de la cuenta" if g.is_account_holder else ""
        console.say(f"Tutor:      {g.full_name} ({Relationship(g.relationship).label}) · {g.phone}{holder}")
    console.say(f"IBAN:       {Iban(c.iban).masked()}")
    if c.slot_ids is None:
        console.say("Horario:    asignación automática (primera franja libre)")
    else:
        console.say("Horario:    " + ", ".join(labels.get(s, s) for s in c.slot_ids))
