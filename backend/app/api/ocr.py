"""Endpoints de OCR — reconocimiento de texto en pantalla (Fase 8 del plan)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app.queue.job_manager import job_manager
from app.services import ocr_service

router = APIRouter(
    prefix="/api/projects/{project_id}/videos/{video_id}/ocr",
    tags=["ocr"],
)


class RunOcrRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    engine_id: str = Field(default="easyocr")
    languages: list[str] = Field(default_factory=lambda: ["es", "en"])
    interval_seconds: float = Field(default=3.0, ge=0.5, le=30.0)

    # Traducción automática opcional: si el usuario especifica un idioma
    # de destino, el texto detectado se traduce automáticamente al
    # terminar el OCR, sin necesitar un paso manual aparte.
    translate_to: str | None = Field(
        default=None,
        description="Código de idioma de destino (ej. 'en'). None = no traducir, solo texto original.",
    )
    translation_engine_id: str = Field(default="nllb-200-distilled-600m")
    source_language: str | None = Field(
        default=None,
        description="Idioma de origen para la traducción. None = usa el primero de 'languages'.",
    )


class UpdateDetectionRequest(BaseModel):
    text: str | None = None
    included: bool | None = None


class TranslateOcrRequest(BaseModel):
    engine_id: str = Field(default="nllb-200-distilled-600m")
    source_language: str
    target_language: str


@router.post("")
def run_ocr(project_id: str, video_id: int, body: RunOcrRequest):
    job = job_manager.create(kind=f"ocr:{video_id}")

    def task(on_progress):
        return ocr_service.run_ocr(
            project_id, video_id, body.engine_id, body.languages, body.interval_seconds, on_progress,
            translate_to=body.translate_to,
            translation_engine_id=body.translation_engine_id,
            source_language=body.source_language,
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}


@router.get("")
def list_detections(project_id: str, video_id: int):
    return {"detections": ocr_service.list_ocr_detections(project_id, video_id)}


@router.patch("/{detection_id}")
def update_detection(project_id: str, video_id: int, detection_id: int, body: UpdateDetectionRequest):
    try:
        return ocr_service.update_detection(project_id, video_id, detection_id, body.text, body.included)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{detection_id}")
def delete_detection(project_id: str, video_id: int, detection_id: int):
    try:
        ocr_service.delete_detection(project_id, video_id, detection_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}


@router.get("/{detection_id}/frame")
def get_frame(project_id: str, video_id: int, detection_id: int):
    try:
        path = ocr_service.get_frame_path(project_id, video_id, detection_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(path, media_type="image/jpeg")


@router.post("/translate")
def translate_ocr(project_id: str, video_id: int, body: TranslateOcrRequest):
    job = job_manager.create(kind=f"ocr-translate:{video_id}")

    def task(on_progress):
        return ocr_service.translate_ocr_detections(
            project_id, video_id, body.engine_id, body.source_language, body.target_language, on_progress
        )

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}
