"""Traducción de errores de dominio a respuestas HTTP.

Formato único de error, estable para el frontend::

    {"error": {"code": "class_full", "message": "...", "field": null}}
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from samacademy.domain.errors import (
    AuthenticationError,
    CapacityError,
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)

logger = logging.getLogger(__name__)

# Del más específico al más general: gana la primera coincidencia.
_MAPPING: list[tuple[type[DomainError], int, str]] = [
    (AuthenticationError, 401, "unauthenticated"),
    (PermissionDeniedError, 403, "forbidden"),
    (NotFoundError, 404, "not_found"),
    (CapacityError, 409, "class_full"),
    (ConflictError, 409, "conflict"),
    (ValidationError, 422, "validation_error"),
]


def error_body(code: str, message: str, field: str | None = None, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "field": field, **extra}}


async def _domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    status, code = next(((s, c) for t, s, c in _MAPPING if isinstance(exc, t)), (400, "domain_error"))
    field = exc.field if isinstance(exc, ValidationError) else None
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(error_body(code, str(exc), field), status_code=status, headers=headers)


async def _request_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
    first = details[0] if details else {"field": None, "message": "Petición no válida."}
    return JSONResponse(
        error_body("invalid_request", f"Petición no válida: {first['message']}", first["field"], details=details),
        status_code=422,
    )


async def _unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    # Nunca se devuelven trazas ni detalles internos al cliente.
    logger.exception("Error no controlado", exc_info=exc)
    return JSONResponse(error_body("internal_error", "Error interno del servidor."), status_code=500)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _request_validation_error)
    app.add_exception_handler(Exception, _unexpected_error)
