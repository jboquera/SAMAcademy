"""Dependencias de FastAPI: aplicación, autenticación y ámbito de academia."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from samacademy.application.security import Principal
from samacademy.bootstrap import Application
from samacademy.domain.errors import AuthenticationError

_bearer = HTTPBearer(
    auto_error=False,
    description="Token emitido con `samacademy token crear`. Cabecera: `Authorization: Bearer <token>`.",
)


def get_application(request: Request) -> Application:
    application: Application = request.app.state.application
    return application


AppDep = Annotated[Application, Depends(get_application)]


def current_principal(
    app: AppDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if credentials is None:
        raise AuthenticationError("Falta la cabecera 'Authorization: Bearer <token>'.")
    return app.authenticate.execute(credentials.credentials)


PrincipalDep = Annotated[Principal, Depends(current_principal)]


def academy_scope(
    academy_id: Annotated[str, Path(description="Identificador de la academia", examples=["valencia-centro"])],
    principal: PrincipalDep,
) -> str:
    """Comprueba que quien llama puede operar sobre la academia de la URL."""
    return principal.ensure_can_access(academy_id)


AcademyDep = Annotated[str, Depends(academy_scope)]


def require_superadmin(principal: PrincipalDep) -> Principal:
    principal.ensure_superadmin()
    return principal


SuperadminDep = Annotated[Principal, Depends(require_superadmin)]
