"""Identidad y control de acceso.

- ``Principal``: quién hace la petición y qué puede hacer. Es independiente de
  cómo se haya autenticado (token propio hoy, OIDC/JWT mañana).
- ``ApiToken``: credencial Bearer emitida por el superusuario. Solo se guarda
  el hash SHA-256 del secreto; el token en claro se muestra una única vez.

Roles:

- ``superadmin``: acceso a todas las academias; único que crea academias,
  cambia su configuración horaria y emite tokens.
- ``franchisee``: acceso exclusivo a su academia.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from samacademy.application.dto import Serializable
from samacademy.application.ports import Clock, IdGenerator, UnitOfWorkFactory
from samacademy.domain.academy import normalize_academy_id
from samacademy.domain.errors import (
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from samacademy.domain.text import fold

TOKEN_PREFIX = "sam"
_TOKEN = re.compile(rf"{TOKEN_PREFIX}_([0-9a-f]{{32}})_([A-Za-z0-9_-]{{20,}})")


class Role(StrEnum):
    SUPERADMIN = "superadmin"
    FRANCHISEE = "franchisee"

    @property
    def label(self) -> str:
        return {"superadmin": "Superusuario", "franchisee": "Franquiciado"}[self.value]

    @classmethod
    def parse(cls, raw: str) -> Role:
        aliases = {
            "superadmin": cls.SUPERADMIN,
            "superusuario": cls.SUPERADMIN,
            "admin": cls.SUPERADMIN,
            "franchisee": cls.FRANCHISEE,
            "franquiciado": cls.FRANCHISEE,
        }
        try:
            return aliases[fold(raw)]
        except KeyError:
            raise ValidationError(f"Rol no reconocido: {raw!r} (superadmin o franquiciado).", "role") from None


@dataclass(frozen=True, slots=True)
class Principal:
    id: str
    name: str
    role: Role
    academy_id: str | None = None

    @property
    def is_superadmin(self) -> bool:
        return self.role is Role.SUPERADMIN

    def can_access(self, academy_id: str) -> bool:
        return self.is_superadmin or self.academy_id == academy_id

    def ensure_can_access(self, academy_id: str) -> str:
        """Devuelve el ``academy_id`` normalizado o lanza ``PermissionDeniedError``."""
        normalized = normalize_academy_id(academy_id)
        if not self.can_access(normalized):
            raise PermissionDeniedError("No tienes acceso a esta academia.")
        return normalized

    def ensure_superadmin(self) -> None:
        if not self.is_superadmin:
            raise PermissionDeniedError("Esta operación solo está permitida al superusuario.")


@dataclass(frozen=True, slots=True)
class ApiToken:
    id: str
    name: str
    role: Role
    secret_hash: str
    created_at: datetime
    academy_id: str | None = None
    revoked_at: datetime | None = None

    def __post_init__(self) -> None:
        name = (self.name or "").strip()
        if not name:
            raise ValidationError("El nombre del token es obligatorio.", "name")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "role", Role(self.role))
        if self.role is Role.FRANCHISEE and not self.academy_id:
            raise ValidationError("Un token de franquiciado debe estar asociado a una academia.", "academy_id")
        if self.role is Role.SUPERADMIN and self.academy_id:
            raise ValidationError("Un token de superusuario no se asocia a ninguna academia.", "academy_id")
        if self.academy_id:
            object.__setattr__(self, "academy_id", normalize_academy_id(self.academy_id))

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def matches(self, secret: str) -> bool:
        return hmac.compare_digest(self.secret_hash, hash_secret(secret))

    def principal(self) -> Principal:
        return Principal(id=self.id, name=self.name, role=self.role, academy_id=self.academy_id)


def hash_secret(secret: str) -> str:
    # Los secretos son aleatorios de 256 bits: SHA-256 basta (no hace falta un KDF lento).
    return hashlib.sha256(secret.encode()).hexdigest()


# ------------------------------------------------------------------ vistas


@dataclass(frozen=True, slots=True)
class PrincipalView(Serializable):
    id: str
    name: str
    role: str
    academy_id: str | None


@dataclass(frozen=True, slots=True)
class ApiTokenView(Serializable):
    id: str
    name: str
    role: str
    academy_id: str | None
    created_at: str
    revoked_at: str | None
    active: bool


@dataclass(frozen=True, slots=True)
class IssuedApiToken(Serializable):
    token: str  # Solo se devuelve en la emisión: no se puede recuperar después.
    details: ApiTokenView


def principal_view(p: Principal) -> PrincipalView:
    return PrincipalView(id=p.id, name=p.name, role=p.role.value, academy_id=p.academy_id)


def token_view(t: ApiToken) -> ApiTokenView:
    return ApiTokenView(
        id=t.id,
        name=t.name,
        role=t.role.value,
        academy_id=t.academy_id,
        created_at=t.created_at.isoformat(timespec="seconds"),
        revoked_at=t.revoked_at.isoformat(timespec="seconds") if t.revoked_at else None,
        active=t.is_active,
    )


# -------------------------------------------------------------- casos de uso


class IssueApiToken:
    def __init__(self, uow: UnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def execute(self, name: str, role: str, academy_id: str | None = None) -> IssuedApiToken:
        secret = secrets.token_urlsafe(32)
        token = ApiToken(
            id=self._ids.new_id(),
            name=name,
            role=Role.parse(role),
            secret_hash=hash_secret(secret),
            created_at=self._clock.now(),
            academy_id=academy_id or None,
        )
        with self._uow() as uow:
            if token.academy_id:
                uow.academies.get(token.academy_id)  # NotFoundError si no existe
            uow.tokens.save(token)
            uow.commit()
        return IssuedApiToken(token=f"{TOKEN_PREFIX}_{token.id}_{secret}", details=token_view(token))


class ListApiTokens:
    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self) -> list[ApiTokenView]:
        with self._uow() as uow:
            tokens = uow.tokens.list_all()
        return [token_view(t) for t in sorted(tokens, key=lambda t: t.created_at)]


class RevokeApiToken:
    def __init__(self, uow: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def execute(self, token_id: str) -> ApiTokenView:
        with self._uow() as uow:
            token = uow.tokens.get(token_id)
            if token.is_active:
                token = replace(token, revoked_at=self._clock.now())
                uow.tokens.save(token)
                uow.commit()
        return token_view(token)


class AuthenticateToken:
    """Traduce un token Bearer en un ``Principal`` o lanza ``AuthenticationError``.

    El mensaje de error es siempre el mismo para no revelar si el token existe.
    """

    def __init__(self, uow: UnitOfWorkFactory) -> None:
        self._uow = uow

    def execute(self, raw_token: str | None) -> Principal:
        match = _TOKEN.fullmatch((raw_token or "").strip())
        if match is None:
            raise AuthenticationError("Credenciales no válidas.")
        token_id, secret = match.groups()
        try:
            with self._uow() as uow:
                token = uow.tokens.get(token_id)
        except NotFoundError:
            raise AuthenticationError("Credenciales no válidas.") from None
        if not token.is_active or not token.matches(secret):
            raise AuthenticationError("Credenciales no válidas.")
        return token.principal()
