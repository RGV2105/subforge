"""Endpoints de procesamiento por lotes (Fase 12 del plan)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import batch_service

router = APIRouter(prefix="/api/projects/{project_id}/batch", tags=["batch"])


class CreateQueueRequest(BaseModel):
    name: str
    video_ids: list[int]
    steps: list[str] = Field(default_factory=lambda: ["extract_audio", "transcribe"])
    config: dict = Field(default_factory=dict)


@router.post("")
def create_queue(project_id: str, body: CreateQueueRequest):
    try:
        return batch_service.create_queue(project_id, body.name, body.video_ids, body.steps, body.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("")
def list_queues(project_id: str):
    return {"queues": batch_service.list_queues(project_id)}


@router.get("/{queue_id}")
def get_queue(project_id: str, queue_id: int):
    try:
        return batch_service.get_queue(project_id, queue_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{queue_id}/start")
def start_queue(project_id: str, queue_id: int):
    try:
        batch_service.start_queue(project_id, queue_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"started": True}


@router.post("/{queue_id}/pause")
def pause_queue(project_id: str, queue_id: int):
    batch_service.pause_queue(queue_id)
    return {"paused": True}


@router.post("/{queue_id}/resume")
def resume_queue(project_id: str, queue_id: int):
    try:
        batch_service.resume_queue(project_id, queue_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"resumed": True}


@router.post("/{queue_id}/cancel")
def cancel_queue(project_id: str, queue_id: int):
    batch_service.cancel_queue(queue_id)
    return {"cancelled": True}


@router.delete("/{queue_id}")
def delete_queue(project_id: str, queue_id: int):
    try:
        batch_service.delete_queue(project_id, queue_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}
