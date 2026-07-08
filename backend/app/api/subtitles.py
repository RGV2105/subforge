"""Endpoints de generación de subtítulos (Fase 9 del plan)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.services import subtitle_service
from app.services.project_service import get_project_dir

router = APIRouter(
    prefix="/api/projects/{project_id}/videos/{video_id}/subtitles",
    tags=["subtitles"],
)


class SubtitleRulesRequest(BaseModel):
    max_chars_per_line: int = Field(default=42, ge=10, le=100)
    max_lines: int = Field(default=2, ge=1, le=3)
    max_chars_per_second: float = Field(default=17.0, ge=5, le=40)
    min_duration: float = Field(default=1.0, ge=0.1, le=5)
    max_duration: float = Field(default=7.0, ge=1, le=15)


class PreviewRequest(BaseModel):
    source: str = Field(default="original", pattern="^(original|translated)$")
    include_ocr: bool = False
    rules: SubtitleRulesRequest = Field(default_factory=SubtitleRulesRequest)


class ExportRequest(PreviewRequest):
    format: str = Field(default="srt")


def _to_rules(body_rules: SubtitleRulesRequest) -> subtitle_service.SubtitleRules:
    return subtitle_service.SubtitleRules(
        max_chars_per_line=body_rules.max_chars_per_line,
        max_lines=body_rules.max_lines,
        max_chars_per_second=body_rules.max_chars_per_second,
        min_duration=body_rules.min_duration,
        max_duration=body_rules.max_duration,
    )


@router.post("/preview")
def preview_subtitles(project_id: str, video_id: int, body: PreviewRequest):
    cues = subtitle_service.build_cues(
        project_id, video_id,
        source=body.source, rules=_to_rules(body.rules), include_ocr=body.include_ocr,
    )
    return {
        "cue_count": len(cues),
        "cues": [{"start": c.start, "end": c.end, "text": c.text} for c in cues],
    }


@router.post("/export")
def export_subtitles(project_id: str, video_id: int, body: ExportRequest):
    if body.format not in subtitle_service.SUPPORTED_FORMATS:
        opciones = ", ".join(subtitle_service.SUPPORTED_FORMATS)
        raise HTTPException(status_code=400, detail=f"Formato inválido. Opciones: {opciones}")

    try:
        path = subtitle_service.export_subtitles(
            project_id, video_id,
            format=body.format, source=body.source,
            rules=_to_rules(body.rules), include_ocr=body.include_ocr,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {"filename": path.name}


@router.get("/download/{filename}")
def download_subtitle_file(project_id: str, video_id: int, filename: str):
    project_dir = get_project_dir(project_id)
    path = project_dir / "subtitles" / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Archivo de subtítulos no encontrado.")
    return FileResponse(path, filename=filename, media_type="application/octet-stream")
