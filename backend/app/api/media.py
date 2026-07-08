"""Endpoints de importación de videos (Fase 3) y extracción de audio (Fase 4)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.queue.job_manager import job_manager
from app.services import media_service

router = APIRouter(prefix="/api/projects/{project_id}/videos", tags=["media"])


class ImportVideoRequest(BaseModel):
    path: str


class ExtractAudioRequest(BaseModel):
    sample_rate: int = Field(default=16000, description="Frecuencia de muestreo en Hz")
    channels: int = Field(default=1, ge=1, le=2, description="1 = mono, 2 = estéreo")


@router.get("")
def list_videos(project_id: str):
    try:
        return {"videos": media_service.list_videos(project_id)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("")
def import_video(project_id: str, body: ImportVideoRequest):
    try:
        return media_service.import_video(project_id, body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        # errores de ffmpeg/ffprobe (no instalado, archivo corrupto, etc.)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{video_id}/thumbnail")
def get_thumbnail(project_id: str, video_id: int):
    try:
        thumbnail_path = media_service.get_thumbnail_path(project_id, video_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(thumbnail_path, media_type="image/jpeg")


@router.get("/{video_id}/stream")
def stream_video(project_id: str, video_id: int):
    """
    Sirve el archivo de video original para el reproductor de la Fase 10
    (Vista previa). `FileResponse` de Starlette soporta pedidos `Range`
    automáticamente, así que el elemento <video> del navegador puede
    buscar cualquier punto sin descargar el archivo completo — esencial
    para no romper con películas de 2+ horas.
    """
    try:
        path = media_service.get_video_file_path(project_id, video_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(path)


@router.post("/{video_id}/audio")
def extract_audio(project_id: str, video_id: int, body: ExtractAudioRequest):
    """
    Lanza la extracción de audio como job en background (puede tardar
    desde segundos hasta un par de minutos en videos largos), reportando
    progreso real vía WebSocket en /ws/jobs/{job_id}, igual que la
    descarga de modelos de IA.
    """
    job = job_manager.create(kind=f"extract-audio:{video_id}")

    def task(on_progress):
        return media_service.extract_audio_for_video(
            project_id, video_id,
            sample_rate=body.sample_rate,
            channels=body.channels,
            on_progress=on_progress,
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}


@router.delete("/{video_id}")
def delete_video(project_id: str, video_id: int):
    try:
        media_service.delete_video(project_id, video_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}
