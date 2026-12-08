"""CLI de administración (superusuario) y demostrador del backend.

Ejemplos::

    samacademy academia crear --id valencia-centro --nombre "SAM Valencia Centro"
    samacademy academia configurar valencia-centro --cierre 21:00 --max-alumnos 8
    samacademy horario valencia-centro --disponibles
    samacademy alumno alta valencia-centro
    samacademy alumno alta valencia-centro --desde-json examples/alumno.json --franjas auto
    samacademy alumno listar valencia-centro
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from samacademy import __version__
from samacademy.application.dto import (
    AcademyView,
    AddressInput,
    CreateAcademyCommand,
    EnrolStudentCommand,
    GuardianInput,
    ScheduleInput,
    StudentView,
    UpdateScheduleCommand,
)
from samacademy.bootstrap import DATA_DIR_ENV, Application, build_file_application
from samacademy.domain.errors import DomainError, ValidationError
from samacademy.infrastructure.system import SystemClock
from samacademy.interfaces.cli.console import Console, table
from samacademy.interfaces.cli.enrolment_wizard import run_enrolment_wizard

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_CANCELLED = 130

Handler = Callable[[Application, argparse.Namespace, Console], int]


# ------------------------------------------------------------------ salida


def _emit_json(console: Console, data: Any) -> None:
    if isinstance(data, list):
        data = [item.to_dict() for item in data]
    elif hasattr(data, "to_dict"):
        data = data.to_dict()
    console.say(json.dumps(data, ensure_ascii=False, indent=2))


def _show_academy(console: Console, a: AcademyView) -> None:
    s = a.schedule
    console.say(f"{a.name} ({a.id})")
    console.say(f"  Días:                 {', '.join(s.opening_days)}")
    console.say(f"  Horario:              {s.opening_time}-{s.closing_time}")
    console.say(f"  Duración de sesión:   {s.session_duration_minutes} min")
    console.say(f"  Sesiones por alumno:  {s.sessions_per_week} por semana")
    console.say(f"  Máx. alumnos/clase:   {s.max_students_per_class}")
    console.say(f"  Franjas semanales:    {s.weekly_slots} (capacidad: {s.weekly_capacity} alumnos)")
    console.say(f"  Alumnos activos:      {a.active_students}")


def _show_student(console: Console, s: StudentView) -> None:
    console.say(f"{s.full_name}  [{s.id}]")
    console.say(f"  Nacimiento:  {s.birth_date} ({s.age} años)")
    if s.level:
        console.say(f"  Nivel:       {s.level}")
    a = s.address
    console.say(
        f"  Dirección:   {a.street}, {a.postal_code} {a.city}{', ' + a.province if a.province else ''} ({a.country})"
    )
    for g in s.guardians:
        extra = " · titular de la cuenta" if g.is_account_holder else ""
        contact = " · ".join(x for x in (g.phone, g.email, g.id_document) if x)
        console.say(f"  {g.relationship + ':':<12} {g.full_name} · {contact}{extra}")
    console.say(f"  IBAN:        {s.iban_masked}")
    console.say(f"  Horario:     {'; '.join(s.slot_labels)}")
    console.say(f"  Alta:        {s.enrolled_at}")


# ------------------------------------------------------------- academias


def _schedule_input(args: argparse.Namespace) -> ScheduleInput:
    days = [d for d in args.dias.split(",") if d.strip()] if args.dias else None
    return ScheduleInput(
        opening_days=days,
        opening_time=args.apertura,
        closing_time=args.cierre,
        session_duration_minutes=args.duracion,
        sessions_per_week=args.sesiones_semana,
        max_students_per_class=args.max_alumnos,
    )


def cmd_academy_create(app: Application, args: argparse.Namespace, console: Console) -> int:
    view = app.create_academy.execute(CreateAcademyCommand(args.id, args.nombre, _schedule_input(args)))
    if args.json:
        _emit_json(console, view)
    else:
        console.say("✓ Academia creada.")
        _show_academy(console, view)
    return EXIT_OK


def cmd_academy_configure(app: Application, args: argparse.Namespace, console: Console) -> int:
    view = app.update_schedule.execute(UpdateScheduleCommand(args.academia, _schedule_input(args)))
    if args.json:
        _emit_json(console, view)
    else:
        console.say("✓ Configuración actualizada.")
        _show_academy(console, view)
    return EXIT_OK


def cmd_academy_list(app: Application, args: argparse.Namespace, console: Console) -> int:
    views = app.list_academies.execute()
    if args.json:
        _emit_json(console, views)
    elif not views:
        console.say("No hay academias. Crea una con: samacademy academia crear --id ID --nombre NOMBRE")
    else:
        console.say(
            table(
                ["ID", "Nombre", "Horario", "Alumnos"],
                [
                    (
                        a.id,
                        a.name,
                        f"{', '.join(d[:3] for d in a.schedule.opening_days)} "
                        f"{a.schedule.opening_time}-{a.schedule.closing_time}",
                        f"{a.active_students}/{a.schedule.weekly_capacity}",
                    )
                    for a in views
                ],
            )
        )
    return EXIT_OK


def cmd_academy_show(app: Application, args: argparse.Namespace, console: Console) -> int:
    view = app.get_academy.execute(args.academia)
    if args.json:
        _emit_json(console, view)
    else:
        _show_academy(console, view)
    return EXIT_OK


def cmd_slots(app: Application, args: argparse.Namespace, console: Console) -> int:
    slots = app.list_slots.execute(args.academia, only_available=args.disponibles)
    if args.json:
        _emit_json(console, slots)
    elif not slots:
        console.say("No hay franjas con plazas libres.")
    else:
        console.say(
            table(
                ["Franja", "Día", "Hora", "Ocupación", "Libres"],
                [(s.id, s.weekday, f"{s.start}-{s.end}", f"{s.enrolled}/{s.capacity}", s.free) for s in slots],
            )
        )
    return EXIT_OK


# ---------------------------------------------------------------- alumnos


def _require(data: dict[str, Any], key: str, where: str = "") -> Any:
    if key not in data:
        raise ValidationError(f"Falta el campo '{where}{key}' en el JSON.", key)
    return data[key]


def enrolment_command_from_dict(academy_id: str, data: dict[str, Any]) -> EnrolStudentCommand:
    """Formato JSON de alta (el mismo que aceptará la API HTTP)."""
    if not isinstance(data, dict):
        raise ValidationError("El JSON de alta debe ser un objeto.")
    address = _require(data, "address")
    guardians = _require(data, "guardians")
    if not isinstance(address, dict) or not isinstance(guardians, list):
        raise ValidationError("'address' debe ser un objeto y 'guardians' una lista.")
    for g in guardians:
        if not isinstance(g, dict):
            raise ValidationError("Cada elemento de 'guardians' debe ser un objeto.")
    slot_ids = data.get("slot_ids")
    return EnrolStudentCommand(
        academy_id=academy_id,
        first_name=_require(data, "first_name"),
        last_name=_require(data, "last_name"),
        birth_date=_require(data, "birth_date"),
        level=data.get("level"),
        address=AddressInput(
            street=_require(address, "street", "address."),
            postal_code=str(_require(address, "postal_code", "address.")),
            city=_require(address, "city", "address."),
            province=address.get("province", ""),
            country=address.get("country", "ES"),
        ),
        guardians=[
            GuardianInput(
                full_name=_require(g, "full_name", "guardians[]."),
                relationship=_require(g, "relationship", "guardians[]."),
                phone=str(_require(g, "phone", "guardians[].")),
                email=g.get("email"),
                id_document=g.get("id_document"),
                # Con un único tutor, es el titular salvo que se diga lo contrario.
                is_account_holder=bool(g.get("is_account_holder", len(guardians) == 1)),
            )
            for g in guardians
        ],
        iban=_require(data, "iban"),
        slot_ids=list(slot_ids) if slot_ids else None,
    )


def _parse_slots_flag(raw: str | None) -> tuple[bool, list[str] | None]:
    """Devuelve (se_indicó, valor)."""
    if raw is None:
        return False, None
    if raw.strip().lower() == "auto":
        return True, None
    return True, [s.strip() for s in raw.split(",") if s.strip()]


def cmd_student_enrol(app: Application, args: argparse.Namespace, console: Console) -> int:
    given, slots = _parse_slots_flag(args.franjas)
    if args.desde_json:
        try:
            data = json.loads(Path(args.desde_json).read_text(encoding="utf-8"))
        except OSError as exc:
            raise ValidationError(f"No se puede leer {args.desde_json}: {exc.strerror}") from None
        except json.JSONDecodeError as exc:
            raise ValidationError(f"JSON no válido en {args.desde_json}: {exc}") from None
        command = enrolment_command_from_dict(args.academia, data)
    else:
        academy = app.get_academy.execute(args.academia)
        available = app.list_slots.execute(academy.id, only_available=True)
        if len(available) < academy.schedule.sessions_per_week:
            console.error("Error: no quedan plazas libres en el horario de esta academia.")
            return EXIT_ERROR
        collected = run_enrolment_wizard(
            console,
            academy.id,
            academy.name,
            available,
            academy.schedule.sessions_per_week,
            SystemClock().now().date(),
        )
        if collected is None:
            console.say("Alta cancelada. No se ha guardado nada.")
            return EXIT_CANCELLED
        command = collected
    if given:
        command = replace(command, slot_ids=slots)

    view = app.enrol_student.execute(command)
    if args.json:
        _emit_json(console, view)
    else:
        console.say()
        console.say("✓ Alumno dado de alta.")
        _show_student(console, view)
    return EXIT_OK


def cmd_student_list(app: Application, args: argparse.Namespace, console: Console) -> int:
    students = app.list_students.execute(args.academia)
    if args.json:
        _emit_json(console, students)
    elif not students:
        console.say("La academia no tiene alumnos.")
    else:
        console.say(
            table(
                ["ID", "Alumno", "Edad", "Nivel", "Horario", "Tutor titular", "IBAN"],
                [
                    (
                        s.id,
                        s.full_name,
                        s.age,
                        s.level or "",
                        "; ".join(s.slot_labels),
                        next(g.full_name for g in s.guardians if g.is_account_holder),
                        s.iban_masked,
                    )
                    for s in students
                ],
            )
        )
    return EXIT_OK


def cmd_student_show(app: Application, args: argparse.Namespace, console: Console) -> int:
    view = app.get_student.execute(args.academia, args.alumno)
    if args.json:
        _emit_json(console, view)
    else:
        _show_student(console, view)
    return EXIT_OK


# ----------------------------------------------------------------- tokens


def cmd_token_issue(app: Application, args: argparse.Namespace, console: Console) -> int:
    issued = app.issue_token.execute(args.nombre, args.rol, args.academia)
    if args.json:
        _emit_json(console, issued)
        return EXIT_OK
    d = issued.details
    console.say("✓ Token creado. Cópialo ahora: no se volverá a mostrar.")
    console.say()
    console.say(f"  {issued.token}")
    console.say()
    scope = f" · academia {d.academy_id}" if d.academy_id else " · todas las academias"
    console.say(f"  {d.name} [{d.id}] · {d.role}{scope}")
    console.say("  Uso: Authorization: Bearer <token>")
    return EXIT_OK


def cmd_token_list(app: Application, args: argparse.Namespace, console: Console) -> int:
    tokens = app.list_tokens.execute()
    if args.json:
        _emit_json(console, tokens)
    elif not tokens:
        console.say("No hay tokens. Crea uno con: samacademy token crear --nombre NOMBRE --rol superadmin")
    else:
        console.say(
            table(
                ["ID", "Nombre", "Rol", "Academia", "Creado", "Estado"],
                [
                    (
                        t.id,
                        t.name,
                        t.role,
                        t.academy_id or "(todas)",
                        t.created_at[:10],
                        "activo" if t.active else f"revocado {t.revoked_at and t.revoked_at[:10]}",
                    )
                    for t in tokens
                ],
            )
        )
    return EXIT_OK


def cmd_token_revoke(app: Application, args: argparse.Namespace, console: Console) -> int:
    view = app.revoke_token.execute(args.token_id)
    if args.json:
        _emit_json(console, view)
    else:
        console.say(f"✓ Token revocado: {view.name} [{view.id}]")
    return EXIT_OK


# ----------------------------------------------------------------- parser


def _add_schedule_args(parser: argparse.ArgumentParser) -> None:
    g = parser.add_argument_group("configuración horaria (opcional)")
    g.add_argument("--dias", metavar="LUN,MAR,...", help="días de apertura separados por comas")
    g.add_argument("--apertura", metavar="HH:MM", help="hora de apertura (por defecto 16:00)")
    g.add_argument("--cierre", metavar="HH:MM", help="hora de cierre (por defecto 20:00)")
    g.add_argument("--duracion", type=int, metavar="MIN", help="duración de cada sesión en minutos (60)")
    g.add_argument("--sesiones-semana", type=int, metavar="N", help="sesiones semanales por alumno (1)")
    g.add_argument("--max-alumnos", type=int, metavar="N", help="máximo de alumnos por clase (10)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="samacademy",
        description="Herramienta de administración de SAM Academy (superusuario).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data-dir", type=Path, help=f"directorio de datos (por defecto ${DATA_DIR_ENV} o ./data)")
    parser.add_argument("--json", action="store_true", help="salida en JSON (para scripts y pruebas)")
    groups = parser.add_subparsers(dest="group", required=True, metavar="<comando>")

    academy = groups.add_parser("academia", help="gestión de academias (franquicias)")
    academy_actions = academy.add_subparsers(dest="action", required=True, metavar="<acción>")
    p = academy_actions.add_parser("crear", help="crea una academia")
    p.add_argument("--id", required=True, help="identificador, p. ej. valencia-centro")
    p.add_argument("--nombre", required=True, help="nombre comercial")
    _add_schedule_args(p)
    p.set_defaults(handler=cmd_academy_create)
    p = academy_actions.add_parser("configurar", help="cambia la configuración horaria")
    p.add_argument("academia")
    _add_schedule_args(p)
    p.set_defaults(handler=cmd_academy_configure)
    p = academy_actions.add_parser("listar", help="lista las academias")
    p.set_defaults(handler=cmd_academy_list)
    p = academy_actions.add_parser("ver", help="muestra una academia")
    p.add_argument("academia")
    p.set_defaults(handler=cmd_academy_show)

    p = groups.add_parser("horario", help="ocupación de las franjas semanales")
    p.add_argument("academia")
    p.add_argument("--disponibles", action="store_true", help="solo franjas con plazas libres")
    p.set_defaults(handler=cmd_slots)

    student = groups.add_parser("alumno", help="gestión de alumnos")
    student_actions = student.add_subparsers(dest="action", required=True, metavar="<acción>")
    p = student_actions.add_parser("alta", help="da de alta un alumno (asistente interactivo)")
    p.add_argument("academia")
    p.add_argument("--desde-json", type=Path, metavar="FICHERO", help="lee los datos de un JSON")
    p.add_argument("--franjas", metavar="IDS|auto", help="p. ej. MON-1600,WED-1700 o 'auto'")
    p.set_defaults(handler=cmd_student_enrol)
    p = student_actions.add_parser("listar", help="lista los alumnos de una academia")
    p.add_argument("academia")
    p.set_defaults(handler=cmd_student_list)
    p = student_actions.add_parser("ver", help="muestra la ficha de un alumno")
    p.add_argument("academia")
    p.add_argument("alumno", help="ID del alumno")
    p.set_defaults(handler=cmd_student_show)

    tokens = groups.add_parser("token", help="credenciales de acceso a la API HTTP")
    token_actions = tokens.add_subparsers(dest="action", required=True, metavar="<acción>")
    p = token_actions.add_parser("crear", help="emite un token (se muestra una sola vez)")
    p.add_argument("--nombre", required=True, help="a quién o a qué pertenece, p. ej. 'Frontend Valencia'")
    p.add_argument("--rol", required=True, help="superadmin o franquiciado")
    p.add_argument("--academia", help="academia del franquiciado (obligatoria para ese rol)")
    p.set_defaults(handler=cmd_token_issue)
    p = token_actions.add_parser("listar", help="lista los tokens emitidos")
    p.set_defaults(handler=cmd_token_list)
    p = token_actions.add_parser("revocar", help="revoca un token")
    p.add_argument("token_id", help="ID del token (no el token en sí)")
    p.set_defaults(handler=cmd_token_revoke)
    return parser


def main(argv: Sequence[str] | None = None, console: Console | None = None) -> int:
    console = console or Console()
    args = build_parser().parse_args(argv)
    app = build_file_application(args.data_dir)
    handler: Handler = args.handler
    try:
        return handler(app, args, console)
    except DomainError as exc:
        console.error(f"Error: {exc}")
        return EXIT_ERROR
    except (EOFError, KeyboardInterrupt):
        console.say("\nOperación cancelada. No se ha guardado nada.")
        return EXIT_CANCELLED


if __name__ == "__main__":
    raise SystemExit(main())
