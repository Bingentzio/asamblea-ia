"""Texts, tags, profiles and connections: what the interface reads to build its screens."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ValidationError

from asamblea import __version__
from asamblea.engine import connections, profiles, tags, workspaces
from asamblea.engine.bootstrap import StartupReport
from asamblea.texts import load_texts, text
from asamblea.web.deps import Db, not_found, require_workspace

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request) -> dict:
    report: StartupReport = request.app.state.startup
    return {
        "status": "ok",
        "version": __version__,
        "fixed_tags": report.fixed_tags,
        "builtin_profiles": report.builtin_profiles,
    }


@router.get("/texts")
def interface_texts() -> dict:
    return load_texts()


@router.get("/tags")
def list_tags(db: Db) -> list[tags.Tag]:
    return tags.list_tags(db)


@router.get("/profiles")
def list_profiles(db: Db, project_id: int | None = None) -> list[profiles.Profile]:
    """The whole catalogue, or only what fits a project (its packs included)."""
    if project_id is None:
        return profiles.list_profiles(db)
    try:
        project = workspaces.get_project(db, project_id)
    except LookupError:
        raise not_found() from None
    return profiles.list_profiles(db, packs=project.packs)


@router.get("/profiles/{profile_id}")
def get_profile(db: Db, profile_id: str) -> profiles.Profile:
    try:
        return profiles.get_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None


def _read_only() -> HTTPException:
    return HTTPException(status_code=409, detail=text("errors.builtin_profile_read_only"))


@router.post("/profiles", status_code=201)
def create_profile(db: Db, data: profiles.ProfileData) -> profiles.Profile:
    return profiles.create_profile(db, data)


@router.put("/profiles/{profile_id}")
def update_profile(db: Db, profile_id: str, data: profiles.ProfileData) -> profiles.Profile:
    try:
        return profiles.update_profile(db, profile_id, data)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None
    except profiles.BuiltinProfileReadOnly:
        raise _read_only() from None


@router.delete("/profiles/{profile_id}", status_code=204, response_class=Response)
def delete_profile(db: Db, profile_id: str) -> None:
    """Reviews keep a copy of each profile as it was, so their minutes do not change."""
    try:
        profiles.delete_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None
    except profiles.BuiltinProfileReadOnly:
        raise _read_only() from None


@router.get("/profiles/{profile_id}/file")
def export_profile(db: Db, profile_id: str) -> Response:
    try:
        profile = profiles.get_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None
    return Response(
        profiles.export_yaml(profile),
        media_type="application/x-yaml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="ficha-{profile.id}.yaml"'},
    )


class ProfileFile(BaseModel):
    text: str


@router.post("/profiles/import", status_code=201)
def import_profile(db: Db, file: ProfileFile) -> profiles.Profile:
    try:
        return profiles.import_yaml(db, file.text)
    except profiles.InvalidProfileFile:
        detail = {"message": text("errors.invalid_profile_file")}
        raise HTTPException(status_code=422, detail=detail) from None


@router.post("/profiles/{profile_id}/duplicate", status_code=201)
def duplicate_profile(db: Db, profile_id: str) -> profiles.Profile:
    try:
        return profiles.duplicate_profile(db, profile_id)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None


class ModelChange(BaseModel):
    model: str = ""


@router.put("/profiles/{profile_id}/model")
def set_profile_model(db: Db, profile_id: str, change: ModelChange) -> profiles.Profile:
    """The model a participant speaks with. A built-in profile gets a copy that has it."""
    try:
        return profiles.set_model(db, profile_id, change.model)
    except profiles.ProfileNotFound:
        raise not_found("errors.profile_not_found") from None
    except ValidationError:
        raise HTTPException(status_code=422, detail={"message": text("errors.unknown_model")}) from None


@router.get("/workspaces")
def list_workspaces(db: Db) -> list[workspaces.Workspace]:
    return workspaces.list_workspaces(db)


class ConnectionView(BaseModel):
    id: int
    name: str
    kind: str
    model: str
    config_dir: str | None = None
    # What to type in a terminal to sign in, for connections that use a session.
    login_command: str | None = None
    # Speakers can open files themselves: what does not fit whole is not left out.
    reads_files: bool = False


class ClaudeCodeInput(BaseModel):
    name: str
    model: str = connections.CLAUDE_CODE_DEFAULT_MODEL
    config_dir: str | None = None


def _connection_view(connection: connections.Connection) -> ConnectionView:
    return ConnectionView(
        id=connection.id,
        name=connection.name,
        kind=connection.kind,
        model=connection.model,
        config_dir=connection.config.get("config_dir"),
        login_command=connections.login_command_for(connection),
        reads_files=connections.reads_files(connection.kind),
    )


def _connection(db, connection_id: int) -> connections.Connection:
    try:
        return connections.get_connection(db, connection_id)
    except LookupError:
        raise not_found("errors.connection_not_found") from None


def _unusable(error: Exception) -> HTTPException:
    """The connection cannot be used: the message of the program or provider, as is."""
    if isinstance(error, connections.ClaudeCodeMissing):
        return HTTPException(422, detail=text("errors.claude_code_missing"))
    if isinstance(error, connections.ConnectionNotAvailable):
        return HTTPException(501, detail=text("errors.connection_not_available"))
    return HTTPException(502, detail=str(error))


@router.get("/workspaces/{workspace_id}/connections")
def list_connections(db: Db, workspace_id: int) -> list[ConnectionView]:
    require_workspace(db, workspace_id)
    return [_connection_view(c) for c in connections.list_connections(db, workspace_id)]


@router.post("/workspaces/{workspace_id}/connections", status_code=201)
def create_connection(db: Db, workspace_id: int, data: ClaudeCodeInput) -> ConnectionView:
    """For now only Claude Code connections are created here; the APIs come later."""
    require_workspace(db, workspace_id)
    try:
        connection = connections.create_claude_code_connection(
            db, workspace_id, data.name, data.model, data.config_dir
        )
    except connections.ConnectionSetupError as error:
        raise HTTPException(422, detail=text(f"errors.connection.{error.code}")) from None
    return _connection_view(connection)


@router.delete("/connections/{connection_id}", status_code=204, response_class=Response)
def delete_connection(db: Db, connection_id: int) -> None:
    _connection(db, connection_id)
    try:
        connections.delete_connection(db, connection_id)
    except connections.ConnectionSetupError as error:
        raise HTTPException(422, detail=text(f"errors.connection.{error.code}")) from None


class AccountView(BaseModel):
    logged_in: bool
    email: str | None = None
    organization: str | None = None
    method: str | None = None
    plan: str | None = None


@router.get("/connections/{connection_id}/account")
def connection_account(db: Db, connection_id: int) -> AccountView | None:
    """Who is signed in, as the official program says. None for connections without a session."""
    try:
        account = connections.account_of(_connection(db, connection_id))
    except (connections.ClaudeCodeMissing, connections.ProviderError) as error:
        raise _unusable(error) from None
    return AccountView(**vars(account)) if account else None


@router.post("/connections/{connection_id}/check")
def check_connection(db: Db, connection_id: int) -> connections.CompletionResult:
    """One small call. A failure comes back with the provider's own message."""
    try:
        return connections.check_connection(_connection(db, connection_id))
    except (
        connections.ClaudeCodeMissing,
        connections.ConnectionNotAvailable,
        connections.ProviderError,
    ) as error:
        raise _unusable(error) from None
