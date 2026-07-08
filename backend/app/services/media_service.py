"""
Servicio de importación de videos (Fase 3) y extracción de audio (Fase 4).

Un video importado NO se copia dentro del proyecto (podría pesar varios
GB) — solo se guarda la referencia a su ruta original, como indica el
plan v2 ("Video (o referencia a ruta externa)"). Lo único que se
almacena físicamente en el proyecto es una miniatura ligera.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.db.models import OcrDetection, Segment, Video
from app.db.session import get_project_session
from app.services import ffmpeg_service
from app.services.project_service import get_project_dir, touch_project

SUPPORTED_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".m4v"}


def import_video(project_id: str, file_path: str) -> dict:
    src = Path(file_path)
    if not src.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {file_path}")
    if not src.is_file():
        raise ValueError(f"La ruta no es un archivo: {file_path}")
    if src.suffix.lower() not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Formato no soportado: '{src.suffix}'. Formatos soportados: {supported}")

    project_dir = get_project_dir(project_id)
    metadata = ffmpeg_service.probe_video(str(src))

    session = get_project_session(project_dir)
    try:
        video = Video(
            filename=src.name,
            original_path=str(src.resolve()),
            duration_seconds=metadata["duration_seconds"],
            fps=metadata["fps"],
            resolution=metadata["resolution"],
            codec=metadata["codec"],
        )
        session.add(video)
        session.commit()
        session.refresh(video)

        thumbnail_path = _generate_thumbnail_safe(project_dir, video.id, str(src), metadata["duration_seconds"])

        touch_project(project_id)
        logger.info(f"Video importado en '{project_id}': {src.name} (id={video.id})")

        return _video_to_dict(session, video, metadata.get("size_bytes"), has_thumbnail=thumbnail_path is not None)
    finally:
        session.close()


def _generate_thumbnail_safe(project_dir: Path, video_id: int, src_path: str, duration: float | None) -> Path | None:
    thumbnails_dir = project_dir / "media" / "thumbnails"
    thumbnail_path = thumbnails_dir / f"{video_id}.jpg"

    # Busca un punto seguro para el frame: 1s adentro, o la mitad del
    # video si dura menos de 2s, para no pedir un timestamp mayor a la
    # duración total en clips muy cortos.
    seek_at = 1.0
    if duration is not None and duration < 2.0:
        seek_at = duration / 2

    try:
        ffmpeg_service.extract_thumbnail(src_path, str(thumbnail_path), at_seconds=seek_at)
        return thumbnail_path
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"No se pudo generar miniatura para video {video_id}: {exc}")
        return None


def _video_to_dict(session: Session, video: Video, size_bytes: int | None, has_thumbnail: bool) -> dict:
    segment_count = session.query(Segment).filter(Segment.video_id == video.id).count()
    translated_count = (
        session.query(Segment)
        .filter(Segment.video_id == video.id, Segment.text_translated.isnot(None))
        .count()
    )
    ocr_detection_count = session.query(OcrDetection).filter(OcrDetection.video_id == video.id).count()
    return {
        "id": video.id,
        "filename": video.filename,
        "original_path": video.original_path,
        "duration_seconds": video.duration_seconds,
        "fps": video.fps,
        "resolution": video.resolution,
        "codec": video.codec,
        "size_bytes": size_bytes,
        "has_thumbnail": has_thumbnail,
        "created_at": video.created_at.isoformat() if video.created_at else None,
        "audio_extracted_path": video.audio_extracted_path,
        "audio_sample_rate": video.audio_sample_rate,
        "audio_channels": video.audio_channels,
        "detected_language": video.detected_language,
        "segment_count": segment_count,
        "translation_target_language": video.translation_target_language,
        "translated_segment_count": translated_count,
        "ocr_detection_count": ocr_detection_count,
    }


def extract_audio_for_video(
    project_id: str,
    video_id: int,
    sample_rate: int = 16000,
    channels: int = 1,
    on_progress=None,
) -> dict:
    """Extrae el audio del video indicado y guarda la referencia en su
    fila de la base de datos del proyecto. Se puede volver a llamar para
    re-extraer con otra configuración — sobreescribe el WAV anterior."""
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado en el proyecto: {video_id}")

        src_path = video.original_path
        if not Path(src_path).exists():
            raise FileNotFoundError(
                f"El archivo original ya no está en esa ubicación: {src_path}. "
                "¿Se movió o eliminó desde que se importó al proyecto?"
            )

        audio_dir = project_dir / "media" / "audio"
        output_path = audio_dir / f"{video_id}.wav"

        ffmpeg_service.extract_audio(
            input_path=src_path,
            output_path=str(output_path),
            sample_rate=sample_rate,
            channels=channels,
            duration_hint=video.duration_seconds,
            on_progress=on_progress,
        )

        video.audio_extracted_path = str(output_path)
        video.audio_sample_rate = sample_rate
        video.audio_channels = channels
        session.commit()
        session.refresh(video)

        touch_project(project_id)
        logger.info(f"Audio extraído para video {video_id} del proyecto '{project_id}'")

        has_thumbnail = (project_dir / "media" / "thumbnails" / f"{video_id}.jpg").exists()
        return _video_to_dict(session, video, size_bytes=None, has_thumbnail=has_thumbnail)
    finally:
        session.close()


def list_videos(project_id: str) -> list[dict]:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        videos = session.query(Video).order_by(Video.created_at).all()
        thumbnails_dir = project_dir / "media" / "thumbnails"
        return [
            _video_to_dict(session, v, size_bytes=None, has_thumbnail=(thumbnails_dir / f"{v.id}.jpg").exists())
            for v in videos
        ]
    finally:
        session.close()


def get_thumbnail_path(project_id: str, video_id: int) -> Path:
    project_dir = get_project_dir(project_id)
    thumbnail_path = project_dir / "media" / "thumbnails" / f"{video_id}.jpg"
    if not thumbnail_path.exists():
        raise FileNotFoundError(f"No hay miniatura para el video {video_id}")
    return thumbnail_path


def get_video_file_path(project_id: str, video_id: int) -> Path:
    """Usado por la Fase 10 (Vista previa) para servir el video directo
    al elemento <video> del frontend. Se sirve el archivo ORIGINAL (no
    una copia) vía HTTP con soporte de Range (FileResponse de Starlette
    lo maneja automáticamente) — así el navegador puede buscar cualquier
    punto del video sin tener que descargarlo/cargarlo completo, algo
    esencial para películas de 2+ horas."""
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado: {video_id}")
        path = Path(video.original_path)
        if not path.exists():
            raise FileNotFoundError(
                f"El archivo original ya no está en esa ubicación: {video.original_path}."
            )
        return path
    finally:
        session.close()


def delete_video(project_id: str, video_id: int) -> None:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado: {video_id}")
        session.delete(video)
        session.commit()
    finally:
        session.close()

    thumbnail_path = project_dir / "media" / "thumbnails" / f"{video_id}.jpg"
    if thumbnail_path.exists():
        thumbnail_path.unlink()

    touch_project(project_id)
    logger.info(f"Video eliminado del proyecto '{project_id}': id={video_id}")
