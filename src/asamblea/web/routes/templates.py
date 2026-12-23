"""Saved questions of a workspace, to start a review from."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from asamblea.engine import templates
from asamblea.texts import text
from asamblea.web.deps import Db, not_found, require_workspace

router = APIRouter(prefix="/api")


@router.get("/workspaces/{workspace_id}/templates")
def list_templates(db: Db, workspace_id: int) -> list[templates.Template]:
    require_workspace(db, workspace_id)
    return templates.list_templates(db, workspace_id)


@router.post("/workspaces/{workspace_id}/templates", status_code=201)
def create_template(db: Db, workspace_id: int, data: templates.TemplateInput) -> templates.Template:
    require_workspace(db, workspace_id)
    try:
        return templates.save_template(db, workspace_id, data)
    except templates.TemplateError as error:
        message = text(f"errors.template.{error.code}", detail=error.detail)
        raise HTTPException(422, detail={"code": error.code, "message": message}) from None


@router.delete("/templates/{template_id}", status_code=204, response_class=Response)
def delete_template(db: Db, template_id: int) -> None:
    try:
        templates.get_template(db, template_id)
    except LookupError:
        raise not_found() from None
    templates.delete_template(db, template_id)
