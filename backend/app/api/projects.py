"""Endpoints de gestión de proyectos (Fase 2 del plan)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services import project_service

router = APIRouter(prefix="/api/projects", tags=["projects"])


class CreateProjectRequest(BaseModel):
    name: str


@router.get("")
def list_projects():
    projects = project_service.list_projects()
    return {"projects": [p.to_dict() for p in projects]}


@router.post("")
def create_project(body: CreateProjectRequest):
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="El nombre del proyecto no puede estar vacío.")
    manifest = project_service.create_project(body.name.strip())
    return manifest.to_dict()


@router.get("/{project_id}")
def get_project(project_id: str):
    try:
        manifest = project_service.open_project(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return manifest.to_dict()


@router.delete("/{project_id}")
def delete_project(project_id: str):
    try:
        project_service.delete_project(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}


@router.post("/{project_id}/backup")
def create_backup(project_id: str):
    try:
        backup_path = project_service.create_backup(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"backup_file": backup_path.name}


@router.get("/{project_id}/backups")
def list_backups(project_id: str):
    try:
        backups = project_service.list_backups(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"backups": backups}


class RestoreBackupRequest(BaseModel):
    backup_filename: str


@router.post("/{project_id}/restore")
def restore_backup(project_id: str, body: RestoreBackupRequest):
    try:
        project_service.restore_backup(project_id, body.backup_filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"restored": True}
