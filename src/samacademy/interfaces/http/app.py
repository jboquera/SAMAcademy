"""Aplicación FastAPI.

Arranque en local::

    samacademy-api                       # http://127.0.0.1:8000/docs
    samacademy-api --port 8080 --data-dir /ruta/datos

Configuración por entorno:

- ``SAMACADEMY_DATA_DIR``: directorio de datos (por defecto ``./data``).
- ``SAMACADEMY_CORS_ORIGINS``: orígenes permitidos para el frontend, separados
  por comas (p. ej. ``http://localhost:5173``). Vacío = sin CORS.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from samacademy import __version__
from samacademy.bootstrap import Application, build_file_application
from samacademy.interfaces.http.errors import install_error_handlers
from samacademy.interfaces.http.routes import API_PREFIX, router

CORS_ORIGINS_ENV = "SAMACADEMY_CORS_ORIGINS"


def _operation_id(route: APIRoute) -> str:
    # IDs estables y legibles para generar el cliente TypeScript desde OpenAPI.
    return route.name


def create_app(application: Application, cors_origins: Sequence[str] = ()) -> FastAPI:
    api = FastAPI(
        title="SAM Academy API",
        version=__version__,
        description="API de gestión de academias de matemáticas (método Singapur).",
        generate_unique_id_function=_operation_id,
    )
    api.state.application = application
    install_error_handlers(api)

    if cors_origins:
        api.add_middleware(
            CORSMiddleware,
            allow_origins=list(cors_origins),
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @api.middleware("http")
    async def no_store(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # Las respuestas contienen datos personales: que ningún proxy ni navegador las guarde.
        response = await call_next(request)
        if request.url.path.startswith(API_PREFIX):
            response.headers["Cache-Control"] = "no-store"
        return response

    @api.get("/health", tags=["sistema"], summary="Estado del servicio")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    api.include_router(router)
    return api


def cors_origins_from_env() -> list[str]:
    return [o.strip() for o in os.environ.get(CORS_ORIGINS_ENV, "").split(",") if o.strip()]


def create_default_app() -> FastAPI:
    """Factoría para ``uvicorn --factory samacademy.interfaces.http.app:create_default_app``."""
    return create_app(build_file_application(), cors_origins_from_env())


def run(argv: Sequence[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="samacademy-api", description="Servidor HTTP de SAM Academy.")
    parser.add_argument("--host", default="127.0.0.1", help="interfaz de escucha (por defecto solo local)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, help="directorio de datos (por defecto $SAMACADEMY_DATA_DIR o ./data)")
    args = parser.parse_args(argv)
    api = create_app(build_file_application(args.data_dir), cors_origins_from_env())
    uvicorn.run(api, host=args.host, port=args.port)


if __name__ == "__main__":
    run()
