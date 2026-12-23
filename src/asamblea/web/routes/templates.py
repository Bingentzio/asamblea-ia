"""Saved questions of a workspace, to start a review from."""

from __future__ import annotations

from fastapi import APIRouter, Response

from asamblea.engine import templates
from asamblea.web.deps import Db, require_workspace

router = APIRouter(prefix="/api")


@router.get("/workspaces/{workspace_id}/templates")
def list_templates(db: Db, workspace_id: int) -> list[templates.Template]:
    require_workspace(db, workspace_id)
    return templates.list_templates(db, workspace_id)


@router.post("/workspaces/{workspace_id}/templates", status_code=201)
def create_template(db: Db, workspace_id: int, data: templates.TemplateInput) -> templates.Template:
    require_workspace(db, workspace_id)
    return templates.save_template(db, workspace_id, data)


@router.delete("/templates/{template_id}", status_code=204, response_class=Response)
def delete_template(db: Db, template_id: int) -> None:
    templates.get_template(db, template_id)
    templates.delete_template(db, template_id)
