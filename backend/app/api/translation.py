"""Endpoints de traducción (Fase 7 del plan)."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.queue.job_manager import job_manager
from app.services import translation_service

router = APIRouter(
    prefix="/api/projects/{project_id}/videos/{video_id}/translation",
    tags=["translation"],
)


class TranslateRequest(BaseModel):
    engine_id: str = Field(default="nllb-200-distilled-600m")
    source_language: str
    target_language: str
    only_dirty: bool = Field(
        default=True,
        description="Si es True (default), solo traduce segmentos nuevos o editados desde la última traducción.",
    )


@router.post("")
def run_translation(project_id: str, video_id: int, body: TranslateRequest):
    job = job_manager.create(kind=f"translate:{video_id}:{body.target_language}")

    def task(on_progress):
        return translation_service.translate_video(
            project_id, video_id,
            body.engine_id, body.source_language, body.target_language,
            body.only_dirty, on_progress,
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}
