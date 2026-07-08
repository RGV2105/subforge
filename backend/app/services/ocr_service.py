"""
Servicio de OCR (Fase 8 del plan).

Pipeline: extraer frames del video a intervalos regulares -> correr el
motor OCR sobre cada uno -> consolidar detecciones que persisten a lo
largo de varios frames consecutivos en una sola entrada con rango de
tiempo (en vez de una fila por frame, que generaría cientos de
duplicados casi idénticos para un cartel que dura 10 segundos en pantalla).
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from app.core.logging import logger
from app.db.models import OcrDetection, Video
from app.db.session import get_project_session
from app.engines.registry import registry
from app.services import ffmpeg_service
from app.services.history_service import log_history
from app.services.project_service import get_project_dir, touch_project

ProgressCallback = Callable[[float, str], None]


def _detection_to_dict(d: OcrDetection) -> dict:
    return {
        "id": d.id,
        "order_index": d.order_index,
        "start_time": d.start_time,
        "end_time": d.end_time,
        "text": d.text,
        "text_translated": d.text_translated,
        "confidence": d.confidence,
        "frame_filename": d.frame_filename,
        "included": d.included,
    }


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _consolidate_detections(
    raw_per_frame: list[tuple[float, str, list[dict]]],
    interval_seconds: float,
) -> list[dict]:
    """
    `raw_per_frame`: lista de (timestamp, ruta_del_frame, detecciones_del_frame).

    Agrupa por texto normalizado: mientras el mismo texto siga
    apareciendo en frames consecutivos, se extiende el `end_time` de una
    única detección en curso. Cuando el texto deja de verse, la
    detección se cierra. Se conserva el primer frame donde apareció como
    miniatura representativa.
    """
    active: dict[str, dict] = {}
    finished: list[dict] = []

    for timestamp, frame_path, detections in raw_per_frame:
        seen_this_frame: set[str] = set()

        for det in detections:
            key = _normalize(det["text"])
            if not key:
                continue
            seen_this_frame.add(key)

            if key in active:
                active[key]["end_time"] = timestamp + interval_seconds
            else:
                active[key] = {
                    "text": det["text"],
                    "start_time": timestamp,
                    "end_time": timestamp + interval_seconds,
                    "confidence": det["confidence"],
                    "source_frame_path": frame_path,
                }

        for key in list(active.keys()):
            if key not in seen_this_frame:
                finished.append(active.pop(key))

    finished.extend(active.values())
    finished.sort(key=lambda d: d["start_time"])
    return finished


def run_ocr(
    project_id: str,
    video_id: int,
    engine_id: str,
    languages: list[str],
    interval_seconds: float = 3.0,
    on_progress: ProgressCallback | None = None,
    translate_to: str | None = None,
    translation_engine_id: str = "nllb-200-distilled-600m",
    source_language: str | None = None,
) -> dict:
    """
    `translate_to`: si se especifica (ej. "en"), automáticamente traduce
    todas las detecciones al terminar el OCR — opcional, el usuario
    decide si quiere solo el texto original o también una traducción.
    Un fallo en la traducción NO hace fallar todo el job: las
    detecciones OCR ya extraídas se conservan igual, y el resultado
    incluye `translation_error` para que el usuario sepa que la
    traducción no se aplicó.
    """
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado en el proyecto: {video_id}")

        if not Path(video.original_path).exists():
            raise FileNotFoundError(
                f"El archivo original ya no está en esa ubicación: {video.original_path}."
            )

        try:
            engine = registry.get_instance(engine_id)
        except KeyError as exc:
            raise ValueError(f"Motor OCR no registrado: '{engine_id}'.") from exc

        if not engine.is_downloaded():
            raise RuntimeError(
                f"El motor OCR '{engine_id}' no está descargado todavía. "
                "Descárgalo desde la sección de motores de IA en Home antes de analizar el video."
            )

        frames_dir = project_dir / "media" / "ocr_frames" / str(video_id)
        if frames_dir.exists():
            shutil.rmtree(frames_dir)
        frames_dir.mkdir(parents=True, exist_ok=True)

        if on_progress:
            on_progress(0, "Extrayendo frames del video...")

        frame_paths = ffmpeg_service.extract_frames(
            video.original_path, str(frames_dir), interval_seconds=interval_seconds
        )
        total_frames = len(frame_paths)
        if total_frames == 0:
            return {"detections_count": 0}

        raw_per_frame: list[tuple[float, str, list[dict]]] = []
        for i, frame_path in enumerate(frame_paths):
            timestamp = i * interval_seconds
            detections = engine.extract_text(frame_path, languages)
            raw_per_frame.append((timestamp, frame_path, detections))
            if on_progress:
                pct = int((i + 1) / total_frames * 90)
                on_progress(pct, f"Analizando frame {i + 1}/{total_frames}...")

        if on_progress:
            on_progress(92, "Consolidando detecciones...")

        consolidated = _consolidate_detections(raw_per_frame, interval_seconds)

        session.query(OcrDetection).filter(OcrDetection.video_id == video_id).delete()

        for i, det in enumerate(consolidated):
            thumb_filename = None
            source_path = det.get("source_frame_path")
            if source_path and Path(source_path).exists():
                thumb_filename = f"thumb_{i}.jpg"
                shutil.copy(source_path, frames_dir / thumb_filename)

            session.add(OcrDetection(
                video_id=video_id,
                order_index=i,
                start_time=det["start_time"],
                end_time=det["end_time"],
                text=det["text"],
                confidence=det["confidence"],
                frame_filename=thumb_filename,
                included=True,
            ))

        session.commit()

        for raw_frame in frames_dir.glob("frame_*.jpg"):
            raw_frame.unlink()

        touch_project(project_id)
        logger.info(
            f"OCR completado para video {video_id} en '{project_id}': "
            f"{len(consolidated)} detecciones ({', '.join(languages)}, motor={engine_id})"
        )
        log_history(
            session, "ocr_run",
            f"OCR con '{engine_id}': {len(consolidated)} detecciones ({', '.join(languages)})."
        )

        result: dict = {"detections_count": len(consolidated)}

        # Traducción automática opcional: el usuario decide si además del
        # texto detectado quiere una traducción, especificando un idioma
        # de destino al lanzar el OCR (en vez de tener que ir después a
        # la pantalla de revisión y traducir a mano).
        if translate_to and len(consolidated) > 0:
            if on_progress:
                on_progress(95, f"Traduciendo texto detectado a '{translate_to}'...")
            try:
                effective_source = source_language or (languages[0] if languages else "es")

                def translation_progress(pct: float, msg: str) -> None:
                    if on_progress:
                        on_progress(95 + pct * 0.05, msg)

                translate_result = translate_ocr_detections(
                    project_id, video_id, translation_engine_id,
                    effective_source, translate_to,
                    on_progress=translation_progress,
                )
                result["translated_count"] = translate_result["translated_count"]
                result["translated_to"] = translate_to
            except Exception as exc:  # noqa: BLE001
                # La traducción es opcional: si falla, no se pierden las
                # detecciones OCR ya guardadas, solo se informa el error.
                logger.warning(f"Traducción automática de OCR falló para video {video_id}: {exc}")
                result["translation_error"] = str(exc)

        if on_progress:
            on_progress(100, "OCR completo.")

        return result
    finally:
        session.close()


def list_ocr_detections(project_id: str, video_id: int) -> list[dict]:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        detections = (
            session.query(OcrDetection)
            .filter(OcrDetection.video_id == video_id)
            .order_by(OcrDetection.order_index)
            .all()
        )
        return [_detection_to_dict(d) for d in detections]
    finally:
        session.close()


def update_detection(
    project_id: str,
    video_id: int,
    detection_id: int,
    text: str | None = None,
    included: bool | None = None,
) -> dict:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        det = session.get(OcrDetection, detection_id)
        if det is None or det.video_id != video_id:
            raise FileNotFoundError(f"Detección OCR no encontrada: {detection_id}")

        if text is not None:
            det.text = text
        if included is not None:
            det.included = included

        session.commit()
        touch_project(project_id)
        return _detection_to_dict(det)
    finally:
        session.close()


def delete_detection(project_id: str, video_id: int, detection_id: int) -> None:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        det = session.get(OcrDetection, detection_id)
        if det is None or det.video_id != video_id:
            raise FileNotFoundError(f"Detección OCR no encontrada: {detection_id}")
        session.delete(det)
        session.commit()
    finally:
        session.close()
    touch_project(project_id)


def get_frame_path(project_id: str, video_id: int, detection_id: int) -> Path:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        det = session.get(OcrDetection, detection_id)
        if det is None or det.video_id != video_id or not det.frame_filename:
            raise FileNotFoundError("No hay miniatura para esta detección.")
        frame_filename = det.frame_filename
    finally:
        session.close()

    path = project_dir / "media" / "ocr_frames" / str(video_id) / frame_filename
    if not path.exists():
        raise FileNotFoundError("El archivo de la miniatura no está en disco.")
    return path


def translate_ocr_detections(
    project_id: str,
    video_id: int,
    engine_id: str,
    source_language: str,
    target_language: str,
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Traduce el texto detectado por OCR, reutilizando el mismo motor de
    traducción (NLLB-200) usado para la transcripción de voz (Fase 7)."""
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        detections = (
            session.query(OcrDetection)
            .filter(OcrDetection.video_id == video_id)
            .order_by(OcrDetection.order_index)
            .all()
        )
        if not detections:
            raise RuntimeError("Este video todavía no tiene detecciones de OCR para traducir.")

        try:
            engine = registry.get_instance(engine_id)
        except KeyError as exc:
            raise ValueError(f"Motor de traducción no registrado: '{engine_id}'.") from exc

        if not engine.is_downloaded():
            raise RuntimeError(f"El motor de traducción '{engine_id}' no está descargado todavía.")

        texts = [d.text for d in detections]
        translated = engine.translate(
            texts, source_lang=source_language, target_lang=target_language, on_progress=on_progress
        )

        for det, translated_text in zip(detections, translated):
            det.text_translated = translated_text

        session.commit()
        touch_project(project_id)
        log_history(
            session, "ocr_translation_run",
            f"Traducción de OCR con '{engine_id}' ({source_language} -> {target_language}): "
            f"{len(detections)} detecciones."
        )

        return {"translated_count": len(detections)}
    finally:
        session.close()
