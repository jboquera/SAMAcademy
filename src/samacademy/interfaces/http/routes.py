"""Endpoints de la API v1.

Las funciones son síncronas a propósito: los casos de uso hacen E/S bloqueante
(ficheros) y FastAPI las ejecuta en un pool de hilos.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from samacademy.application.dto import AcademyView, SlotView, StudentView, UpdateScheduleCommand
from samacademy.application.security import PrincipalView, principal_view
from samacademy.interfaces.http.dependencies import AcademyDep, AppDep, PrincipalDep, SuperadminDep
from samacademy.interfaces.http.schemas import (
    CreateAcademyRequest,
    EnrolStudentRequest,
    ErrorResponse,
    ScheduleChanges,
)

API_PREFIX = "/api/v1"

_ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Token ausente, no válido o revocado"},
    403: {"model": ErrorResponse, "description": "Sin permiso para esta academia u operación"},
    404: {"model": ErrorResponse, "description": "Recurso no encontrado"},
    422: {"model": ErrorResponse, "description": "Datos no válidos"},
}

router = APIRouter(prefix=API_PREFIX, responses=_ERRORS)


@router.get("/me", tags=["identidad"], summary="Quién soy")
def get_me(principal: PrincipalDep) -> PrincipalView:
    return principal_view(principal)


# ------------------------------------------------------------------ academias


@router.get("/academies", tags=["academias"], summary="Academias accesibles")
def list_academies(app: AppDep, principal: PrincipalDep) -> list[AcademyView]:
    """El superusuario ve todas; un franquiciado, solo la suya."""
    return [a for a in app.list_academies.execute() if principal.can_access(a.id)]


@router.post(
    "/academies",
    tags=["academias"],
    summary="Crear academia (superusuario)",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse, "description": "Ya existe una academia con ese identificador"}},
)
def create_academy(body: CreateAcademyRequest, app: AppDep, _: SuperadminDep, response: Response) -> AcademyView:
    view = app.create_academy.execute(body.to_command())
    response.headers["Location"] = f"{API_PREFIX}/academies/{view.id}"
    return view


@router.get("/academies/{academy_id}", tags=["academias"], summary="Ver academia")
def get_academy(academy_id: AcademyDep, app: AppDep) -> AcademyView:
    return app.get_academy.execute(academy_id)


@router.patch(
    "/academies/{academy_id}/schedule",
    tags=["academias"],
    summary="Cambiar configuración horaria (superusuario)",
    responses={409: {"model": ErrorResponse, "description": "El cambio dejaría alumnos en situación inválida"}},
)
def update_schedule(academy_id: AcademyDep, body: ScheduleChanges, app: AppDep, _: SuperadminDep) -> AcademyView:
    """Se rechaza (409) si dejaría alumnos fuera de horario o por encima de la capacidad."""
    return app.update_schedule.execute(UpdateScheduleCommand(academy_id, body.to_input()))


@router.get("/academies/{academy_id}/slots", tags=["horario"], summary="Franjas y ocupación")
def list_slots(academy_id: AcademyDep, app: AppDep, available: bool = False) -> list[SlotView]:
    """`available=true` devuelve solo las franjas con plazas libres."""
    return app.list_slots.execute(academy_id, only_available=available)


# -------------------------------------------------------------------- alumnos


@router.get("/academies/{academy_id}/students", tags=["alumnos"], summary="Listar alumnos")
def list_students(academy_id: AcademyDep, app: AppDep) -> list[StudentView]:
    return app.list_students.execute(academy_id)


@router.post(
    "/academies/{academy_id}/students",
    tags=["alumnos"],
    summary="Dar de alta un alumno",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse, "description": "Clase completa (`class_full`) o alumno duplicado"}},
)
def enrol_student(academy_id: AcademyDep, body: EnrolStudentRequest, app: AppDep, response: Response) -> StudentView:
    view = app.enrol_student.execute(body.to_command(academy_id))
    response.headers["Location"] = f"{API_PREFIX}/academies/{academy_id}/students/{view.id}"
    return view


@router.get("/academies/{academy_id}/students/{student_id}", tags=["alumnos"], summary="Ficha de un alumno")
def get_student(academy_id: AcademyDep, student_id: str, app: AppDep) -> StudentView:
    return app.get_student.execute(academy_id, student_id)
