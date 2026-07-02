"""
Servicio de traducción (Fase 7 del plan).

Traduce los segmentos ya transcritos (Fase 5/6) de un video usando el
motor de traducción elegido (vía Plugin Registry). Implementa una
versión simplificada del Cache Manager del plan v2 (sección 5): por
defecto solo traduce los segmentos marcados `translation_dirty` (los
nuevos, o los que el usuario editó desde la última traducción), en vez
de re-traducir el video completo cada vez.
"""
from __future__ import annotations

from typing import Callable

from app.core.logging import logger
from app.db.models import Segment, Video
from app.db.session import get_project_session
from app.engines.registry import registry
from app.services.history_service import log_history
from app.services.project_service import add_target_language, get_project_dir, touch_project

ProgressCallback = Callable[[float, str], None]


def translate_video(
    project_id: str,
    video_id: int,
    engine_id: str,
    source_language: str,
    target_language: str,
    only_dirty: bool = True,
    on_progress: ProgressCallback | None = None,
) -> dict:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado en el proyecto: {video_id}")

        segments = (
            session.query(Segment)
            .filter(Segment.video_id == video_id)
            .order_by(Segment.order_index)
            .all()
        )
        if not segments:
            raise RuntimeError(
                "Este video todavía no tiene transcripción. Transcríbelo antes de traducir."
            )

        try:
            engine = registry.get_instance(engine_id)
        except KeyError as exc:
            raise ValueError(f"Motor de traducción no registrado: '{engine_id}'.") from exc

        if not engine.is_downloaded():
            raise RuntimeError(
                f"El motor de traducción '{engine_id}' no está descargado todavía. "
                "Descárgalo desde la sección de motores de IA en Home antes de traducir."
            )

        # Cache Manager simplificado: solo se re-traducen los segmentos
        # nuevos o editados desde la última traducción (translation_dirty),
        # a menos que se pida explícitamente re-traducir todo.
        targets = segments if not only_dirty else [
            s for s in segments if s.translation_dirty or s.text_translated is None
        ]

        if not targets:
            logger.info(f"Traducción para video {video_id}: nada que traducir (todo al día).")
            return {
                "translated_count": 0,
                "skipped_count": len(segments),
                "target_language": target_language,
            }

        if on_progress:
            on_progress(0, f"Traduciendo {len(targets)} de {len(segments)} segmentos...")

        texts = [s.text_original for s in targets]
        translated = engine.translate(
            texts,
            source_lang=source_language,
            target_lang=target_language,
            on_progress=on_progress,
        )

        for seg, translated_text in zip(targets, translated):
            seg.text_translated = translated_text
            seg.translation_dirty = False
            seg.translation_engine_used = engine_id

        video.translation_target_language = target_language
        session.commit()

        add_target_language(project_id, target_language)
        touch_project(project_id)

        skipped = len(segments) - len(targets)
        logger.info(
            f"Traducción completada para video {video_id} en '{project_id}': "
            f"{len(targets)} traducidos, {skipped} sin cambios (motor={engine_id}, "
            f"{source_language} -> {target_language})"
        )
        log_history(
            session, "translation_run",
            f"Traducción con '{engine_id}' ({source_language} -> {target_language}): "
            f"{len(targets)} segmentos traducidos, {skipped} sin cambios."
        )

        return {
            "translated_count": len(targets),
            "skipped_count": skipped,
            "target_language": target_language,
        }
    finally:
        session.close()
