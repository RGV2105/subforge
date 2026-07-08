"""Endpoints de exportación de video con subtítulos incrustados (Fase 11)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.queue.job_manager import job_manager
from app.services import export_service, ffmpeg_service, subtitle_service

video_router = APIRouter(
    prefix="/api/projects/{project_id}/videos/{video_id}/export",
    tags=["export"],
)

project_router = APIRouter(
    prefix="/api/projects/{project_id}/exports",
    tags=["export"],
)


class SubtitleRulesInput(BaseModel):
    max_chars_per_line: int = 42
    max_lines: int = 2
    max_chars_per_second: float = 17.0
    min_duration: float = 1.0
    max_duration: float = 7.0


class ExportVideoRequest(BaseModel):
    encoder: str = Field(default="libx264")
    quality: str = Field(default="medium", description="low/medium/high")
    resolution: str | None = Field(default=None, description="ej. '1920x1080', None = mantener original")
    source: str = Field(default="original", description="original/translated")
    include_ocr: bool = Field(default=False)
    rules: SubtitleRulesInput | None = None


@video_router.get("/encoders")
def list_encoders():
    return {"encoders": ffmpeg_service.get_available_encoders()}


@video_router.post("")
def export_video(project_id: str, video_id: int, body: ExportVideoRequest):
    rules = subtitle_service.SubtitleRules(**body.rules.model_dump()) if body.rules else None
    job = job_manager.create(kind=f"export:{video_id}")

    def task(on_progress):
        return export_service.export_video_with_subtitles(
            project_id, video_id,
            encoder=body.encoder, quality=body.quality, resolution=body.resolution,
            source=body.source, include_ocr=body.include_ocr, rules=rules,
            on_progress=on_progress,
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}


@project_router.get("")
def list_exports(project_id: str):
    return {"exports": export_service.list_exports(project_id)}


@project_router.get("/{filename}/download")
def download_export(project_id: str, filename: str):
    try:
        path = export_service.get_export_path(project_id, filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(path, media_type="video/mp4", filename=filename)


@project_router.delete("/{filename}")
def delete_export(project_id: str, filename: str):
    try:
        export_service.delete_export(project_id, filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}
