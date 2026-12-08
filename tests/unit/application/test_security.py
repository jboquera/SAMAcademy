import pytest

from samacademy.application.dto import CreateAcademyCommand
from samacademy.application.security import Principal, Role
from samacademy.bootstrap import Application
from samacademy.domain.errors import AuthenticationError, NotFoundError, PermissionDeniedError, ValidationError


@pytest.fixture
def academy(app: Application) -> str:
    app.create_academy.execute(CreateAcademyCommand("demo", "Demo"))
    return "demo"


def test_issued_token_authenticates(app: Application, academy: str) -> None:
    issued = app.issue_token.execute("Frontend Demo", "franquiciado", academy)
    assert issued.token.startswith(f"sam_{issued.details.id}_")
    principal = app.authenticate.execute(issued.token)
    assert principal == Principal(issued.details.id, "Frontend Demo", Role.FRANCHISEE, "demo")


def test_secret_is_never_listed(app: Application) -> None:
    issued = app.issue_token.execute("Admin", "superadmin")
    secret = issued.token.split("_", 2)[2]
    listed = app.list_tokens.execute()
    assert len(listed) == 1
    assert secret not in repr(listed)


@pytest.mark.parametrize(
    "raw",
    [None, "", "Bearer x", "sam_nope", "sam_" + "0" * 32 + "_" + "x" * 43],
)
def test_invalid_tokens_are_rejected(app: Application, raw: str | None) -> None:
    with pytest.raises(AuthenticationError):
        app.authenticate.execute(raw)


def test_tampered_secret_is_rejected(app: Application) -> None:
    token = app.issue_token.execute("Admin", "superadmin").token
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(AuthenticationError):
        app.authenticate.execute(tampered)


def test_revoked_token_is_rejected(app: Application) -> None:
    issued = app.issue_token.execute("Admin", "superadmin")
    view = app.revoke_token.execute(issued.details.id)
    assert not view.active and view.revoked_at
    with pytest.raises(AuthenticationError):
        app.authenticate.execute(issued.token)


def test_franchisee_token_requires_existing_academy(app: Application) -> None:
    with pytest.raises(ValidationError):
        app.issue_token.execute("Sin academia", "franquiciado")
    with pytest.raises(NotFoundError):
        app.issue_token.execute("Academia fantasma", "franquiciado", "no-existe")


def test_superadmin_token_cannot_be_scoped(app: Application, academy: str) -> None:
    with pytest.raises(ValidationError):
        app.issue_token.execute("Admin", "superadmin", academy)


def test_principal_permissions() -> None:
    admin = Principal("1", "Admin", Role.SUPERADMIN)
    franchisee = Principal("2", "Valencia", Role.FRANCHISEE, "valencia")
    assert admin.ensure_can_access("Cualquiera") == "cualquiera"
    assert franchisee.ensure_can_access("VALENCIA") == "valencia"
    with pytest.raises(PermissionDeniedError):
        franchisee.ensure_can_access("madrid")
    with pytest.raises(PermissionDeniedError):
        franchisee.ensure_superadmin()
    admin.ensure_superadmin()
