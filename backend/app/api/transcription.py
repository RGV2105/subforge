"""Endpoints de transcripción (Fase 5 del plan)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.queue.job_manager import job_manager
from app.services import transcription_service

router = APIRouter(
    prefix="/api/projects/{project_id}/videos/{video_id}/transcription",
    tags=["transcription"],
)


class TranscribeRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_size: str = Field(default="small", description="tiny/base/small/medium/large-v3/large-v3-turbo")
    language: str | None = Field(default=None, description="Código de idioma (ej. 'es'). None = autodetectar.")
    chunk_minutes: float = Field(
        default=10.0, ge=5.0, le=15.0,
        description="Duración de cada bloque en minutos, para videos largos (Fase 14).",
    )
    cpu_threads: int = Field(
        default=0, ge=0,
        description="Hilos de CPU a usar (0 = automático, dejar que la librería decida).",
    )


class SegmentUpdate(BaseModel):
    id: int | None = Field(default=None, description="None = segmento nuevo (creado por una división)")
    start_time: float
    end_time: float
    text_original: str
    text_translated: str | None = Field(default=None, description="None = no tocar la traducción existente")


class SaveSegmentsRequest(BaseModel):
    segments: list[SegmentUpdate]


class ReplaceRequest(BaseModel):
    find: str
    replace: str
    case_sensitive: bool = False


@router.post("")
def run_transcription(project_id: str, video_id: int, body: TranscribeRequest):
    if body.model_size not in transcription_service.MODEL_SIZES:
        opciones = ", ".join(transcription_service.MODEL_SIZES)
        raise HTTPException(status_code=400, detail=f"Tamaño de modelo inválido. Opciones: {opciones}")

    job = job_manager.create(kind=f"transcribe:{video_id}:{body.model_size}")

    def task(on_progress):
        return transcription_service.transcribe_video(
            project_id, video_id, body.model_size, body.language, on_progress,
            chunk_minutes=body.chunk_minutes, cpu_threads=body.cpu_threads,
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}


@router.get("")
def get_transcription(project_id: str, video_id: int):
    try:
        segments = transcription_service.list_segments(project_id, video_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"segments": segments}


@router.put("")
def save_segments(project_id: str, video_id: int, body: SaveSegmentsRequest):
    """
    Guarda el estado completo del editor (Fase 6). Un único endpoint
    cubre edición de texto, unir/dividir frases y borrado — todas esas
    operaciones terminan siendo "esta es la nueva lista de segmentos",
    ver docstring de `transcription_service.save_segments`.
    """
    try:
        return transcription_service.save_segments(
            project_id, video_id,
            [s.model_dump() for s in body.segments],
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/replace")
def replace_text(project_id: str, video_id: int, body: ReplaceRequest):
    try:
        return transcription_service.replace_in_segments(
            project_id, video_id, body.find, body.replace, body.case_sensitive
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/spellcheck")
def spellcheck(project_id: str, video_id: int, language: str = "es"):
    try:
        issues = transcription_service.spellcheck_segments(project_id, video_id, language)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"issues": issues}
