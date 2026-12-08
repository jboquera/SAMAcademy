"""Errores de negocio.

Los mensajes están pensados para mostrarse al usuario final, por eso están en
español. Las capas exteriores los traducen a su medio (código de salida en la
CLI, código HTTP en la futura API).
"""

from __future__ import annotations


class DomainError(Exception):
    """Base de todos los errores de negocio."""


class ValidationError(DomainError):
    """Un dato no cumple las reglas del dominio."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class NotFoundError(DomainError):
    """El recurso solicitado no existe."""


class ConflictError(DomainError):
    """La operación choca con el estado actual del sistema."""


class CapacityError(ConflictError):
    """No quedan plazas en la franja horaria solicitada."""


class AuthenticationError(DomainError):
    """No se ha podido identificar a quien hace la petición (credencial ausente o no válida)."""


class PermissionDeniedError(DomainError):
    """Quien hace la petición está identificado pero no tiene permiso para la operación."""
