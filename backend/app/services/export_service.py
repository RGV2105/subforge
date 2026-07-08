"""
Exportación de video con subtítulos incrustados (Fase 11 del plan).

Reutiliza el generador de subtítulos de la Fase 9 (se exporta primero un
.ass temporal — soporta estilos, útil para personalización futura) y
FFmpeg para "quemarlo" en el video de salida, con el codec/calidad/
resolución que elija el usuario.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Callable

from app.core.logging import logger
from app.db.models import Video
from app.db.session import get_project_session
from app.services import ffmpeg_service, subtitle_service
from app.services.history_service import log_history
from app.services.project_service import get_project_dir, touch_project

ProgressCallback = Callable[[float, str], None]


def export_video_with_subtitles(
    project_id: str,
    video_id: int,
    encoder: str = "libx264",
    quality: str = "medium",
    resolution: str | None = None,
    source: str = "original",
    include_ocr: bool = False,
    rules: subtitle_service.SubtitleRules | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict:
    project_dir = get_project_dir(project_id)

    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado: {video_id}")
        if not Path(video.original_path).exists():
            raise FileNotFoundError(
                f"El archivo original ya no está en esa ubicación: {video.original_path}."
            )
        original_path = video.original_path
        duration = video.duration_seconds
        filename_stem = Path(video.filename).stem
    finally:
        session.close()

    if on_progress:
        on_progress(0, "Generando subtítulos para incrustar...")

    subtitle_path = subtitle_service.export_subtitles(
        project_id, video_id, format="ass", source=source, rules=rules, include_ocr=include_ocr
    )

    exports_dir = project_dir / "exports"
    exports_dir.mkdir(exist_ok=True)
    suffix = "traducido" if source == "translated" else "subtitulado"
    output_filename = f"{filename_stem}_{suffix}.mp4"
    output_path = exports_dir / output_filename

    if on_progress:
        on_progress(2, "Iniciando exportación de video...")

    def scaled_progress(pct: float, msg: str) -> None:
        if on_progress:
            on_progress(2 + pct * 0.98, msg)

    ffmpeg_service.burn_subtitles(
        video_path=original_path,
        subtitle_path=str(subtitle_path),
        output_path=str(output_path),
        encoder=encoder,
        quality=quality,
        resolution=resolution,
        duration_hint=duration,
        on_progress=scaled_progress,
    )

    session = get_project_session(project_dir)
    try:
        touch_project(project_id)
        log_history(
            session, "video_export",
            f"Video exportado con subtítulos incrustados: {output_filename} "
            f"(encoder={encoder}, calidad={quality}, fuente={source})."
        )
    finally:
        session.close()

    size_bytes = output_path.stat().st_size
    logger.info(f"Video exportado: {output_path} ({size_bytes} bytes)")
    return {"filename": output_filename, "size_bytes": size_bytes}


def list_exports(project_id: str) -> list[dict]:
    project_dir = get_project_dir(project_id)
    exports_dir = project_dir / "exports"
    if not exports_dir.exists():
        return []

    result = []
    for f in sorted(exports_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = f.stat()
        result.append({
            "filename": f.name,
            "size_bytes": stat.st_size,
            "created_at": dt.datetime.fromtimestamp(stat.st_mtime).isoformat(),
        })
    return result


def get_export_path(project_id: str, filename: str) -> Path:
    project_dir = get_project_dir(project_id)
    path = project_dir / "exports" / filename
    if not path.exists():
        raise FileNotFoundError(f"Archivo exportado no encontrado: {filename}")
    return path


def delete_export(project_id: str, filename: str) -> None:
    path = get_export_path(project_id, filename)
    path.unlink()
