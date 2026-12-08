"""Tests de la API HTTP: contrato, autenticación, autorización por tenant y errores."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("fastapi")

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from samacademy.application.dto import CreateAcademyCommand
from samacademy.bootstrap import Application
from samacademy.interfaces.http.app import create_app
from samacademy.interfaces.http.routes import router

EXAMPLE = json.loads((Path(__file__).parents[2] / "examples" / "alumno.json").read_text(encoding="utf-8"))

Auth = Callable[[str], dict[str, str]]


@pytest.fixture
def api(app: Application) -> FastAPI:
    for academy_id in ("valencia", "madrid"):
        app.create_academy.execute(CreateAcademyCommand(academy_id, f"SAM {academy_id.title()}"))
    return create_app(app, cors_origins=["http://localhost:5173"])


@pytest.fixture
def client(api: FastAPI) -> TestClient:
    return TestClient(api)


@pytest.fixture
def tokens(app: Application, client: TestClient) -> dict[str, str]:
    return {
        "admin": app.issue_token.execute("Admin", "superadmin").token,
        "valencia": app.issue_token.execute("Franquicia Valencia", "franquiciado", "valencia").token,
    }


@pytest.fixture
def auth(tokens: dict[str, str]) -> Auth:
    return lambda who: {"Authorization": f"Bearer {tokens[who]}"}


def student(**overrides: Any) -> dict[str, Any]:
    return {**EXAMPLE, **overrides}


# ------------------------------------------------------------- autenticación


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_every_api_route_requires_authentication(client: TestClient) -> None:
    routes = [r for r in router.routes if isinstance(r, APIRoute)]
    assert len(routes) == 9
    for route in routes:
        path = route.path.replace("{academy_id}", "valencia").replace("{student_id}", "0" * 32)
        for method in route.methods:
            response = client.request(method, path, json={})
            assert response.status_code == 401, f"{method} {path}"
            assert response.headers["WWW-Authenticate"] == "Bearer"
            assert response.json()["error"]["code"] == "unauthenticated"


def test_invalid_and_revoked_tokens(app: Application, client: TestClient, tokens: dict[str, str]) -> None:
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer basura"}).status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": f"Basic {tokens['admin']}"}).status_code == 401
    token_id = tokens["valencia"].split("_")[1]
    app.revoke_token.execute(token_id)
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['valencia']}"}).status_code == 401


def test_me(client: TestClient, auth: Auth) -> None:
    me = client.get("/api/v1/me", headers=auth("valencia")).json()
    assert (me["role"], me["academy_id"], me["name"]) == ("franchisee", "valencia", "Franquicia Valencia")


# ----------------------------------------------------- autorización (tenant)


def test_franchisee_only_sees_own_academy(client: TestClient, auth: Auth) -> None:
    assert [a["id"] for a in client.get("/api/v1/academies", headers=auth("valencia")).json()] == ["valencia"]
    assert [a["id"] for a in client.get("/api/v1/academies", headers=auth("admin")).json()] == ["madrid", "valencia"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/academies/madrid"),
        ("GET", "/api/v1/academies/madrid/slots"),
        ("GET", "/api/v1/academies/madrid/students"),
        ("POST", "/api/v1/academies/madrid/students"),
        ("GET", "/api/v1/academies/madrid/students/" + "0" * 32),
    ],
)
def test_franchisee_cannot_access_other_academy(client: TestClient, auth: Auth, method: str, path: str) -> None:
    response = client.request(method, path, headers=auth("valencia"), json=student())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_only_superadmin_manages_academies(client: TestClient, auth: Auth) -> None:
    body = {"id": "sevilla", "name": "SAM Sevilla"}
    assert client.post("/api/v1/academies", json=body, headers=auth("valencia")).status_code == 403
    patch = {"closing_time": "21:00"}
    assert client.patch("/api/v1/academies/valencia/schedule", json=patch, headers=auth("valencia")).status_code == 403

    created = client.post("/api/v1/academies", json=body, headers=auth("admin"))
    assert created.status_code == 201
    assert created.headers["Location"] == "/api/v1/academies/sevilla"
    assert client.post("/api/v1/academies", json=body, headers=auth("admin")).status_code == 409

    updated = client.patch("/api/v1/academies/valencia/schedule", json=patch, headers=auth("admin"))
    assert updated.status_code == 200 and updated.json()["schedule"]["closing_time"] == "21:00"


# ------------------------------------------------------------------ alumnos


def test_franchisee_enrols_student_in_chosen_slot(client: TestClient, auth: Auth) -> None:
    response = client.post("/api/v1/academies/valencia/students", json=student(), headers=auth("valencia"))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["slots"] == ["MON-1600"] and body["slot_labels"] == ["Lunes 16:00-17:00"]
    assert body["iban_masked"] == "ES91 **** **** 1332"
    assert "ES9121000418450200051332" not in response.text
    assert response.headers["Location"] == f"/api/v1/academies/valencia/students/{body['id']}"
    assert response.headers["Cache-Control"] == "no-store"

    fetched = client.get(response.headers["Location"], headers=auth("valencia"))
    assert fetched.status_code == 200 and fetched.json() == body
    listed = client.get("/api/v1/academies/valencia/students", headers=auth("valencia")).json()
    assert [s["id"] for s in listed] == [body["id"]]


def test_auto_assignment_and_available_slots(client: TestClient, auth: Auth) -> None:
    body = student(slot_ids=None)
    response = client.post("/api/v1/academies/valencia/students", json=body, headers=auth("valencia"))
    assert response.json()["slots"] == ["MON-1600"]
    slots = client.get("/api/v1/academies/valencia/slots?available=true", headers=auth("valencia")).json()
    assert slots[0]["id"] == "MON-1600" and slots[0]["free"] == 9


def test_full_class_returns_409(client: TestClient, auth: Auth) -> None:
    client.patch("/api/v1/academies/valencia/schedule", json={"max_students_per_class": 1}, headers=auth("admin"))
    url = "/api/v1/academies/valencia/students"
    assert client.post(url, json=student(), headers=auth("valencia")).status_code == 201
    response = client.post(url, json=student(first_name="Otro"), headers=auth("valencia"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "class_full"


def test_duplicate_student_returns_409(client: TestClient, auth: Auth) -> None:
    url = "/api/v1/academies/valencia/students"
    client.post(url, json=student(), headers=auth("valencia"))
    response = client.post(url, json=student(slot_ids=["TUE-1600"]), headers=auth("valencia"))
    assert response.status_code == 409 and response.json()["error"]["code"] == "conflict"


def test_domain_validation_error_returns_422_with_field(client: TestClient, auth: Auth) -> None:
    response = client.post(
        "/api/v1/academies/valencia/students", json=student(iban="ES00 0000"), headers=auth("valencia")
    )
    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "validation_error",
        "message": "El IBAN no tiene un formato válido.",
        "field": "iban",
    }


def test_malformed_request_returns_422_envelope(client: TestClient, auth: Auth) -> None:
    body = student()
    del body["address"]
    body["unexpected"] = True
    response = client.post("/api/v1/academies/valencia/students", json=body, headers=auth("valencia"))
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert {d["field"] for d in error["details"]} == {"address", "unexpected"}


def test_unknown_student_returns_404(client: TestClient, auth: Auth) -> None:
    response = client.get("/api/v1/academies/valencia/students/" + "f" * 32, headers=auth("admin"))
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"


# ------------------------------------------------------------- transversal


def test_cors_preflight_for_frontend(client: TestClient) -> None:
    response = client.options(
        "/api/v1/me",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.options(
        "/api/v1/me", headers={"Origin": "https://malicioso.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in other.headers


def test_openapi_contract(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    assert spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    enrol = spec["paths"]["/api/v1/academies/{academy_id}/students"]["post"]
    assert enrol["operationId"] == "enrol_student"
    assert enrol["responses"]["409"]["content"]["application/json"]["schema"]["$ref"].endswith("ErrorResponse")
