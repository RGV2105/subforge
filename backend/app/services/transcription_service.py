"""
Servicio de transcripción (Fase 5 del plan; chunking y persistencia
incremental añadidos en la Fase 14 "Optimización para videos largos").

Orquesta: tomar el audio ya extraído (Fase 4) de un video del proyecto,
pasarlo por el motor Faster-Whisper elegido (vía Plugin Registry, Fase 1),
y persistir los segmentos resultantes en la tabla `segments` de la base
de datos del proyecto.

Una nueva transcripción REEMPLAZA los segmentos anteriores de ese video
(no los acumula) — si el usuario quiere comparar, primero exportaría o
respaldaría el proyecto (backups, Fase 2).

Para videos largos (más de `CHUNK_THRESHOLD_SECONDS`), el audio se
divide en bloques de `chunk_minutes` (5-15 min recomendado) antes de
pasarlo a Faster-Whisper, en vez de procesar el archivo completo de una
sola vez. Esto acota el pico de memoria del modelo, y cada bloque se
persiste en la base de datos apenas termina (no se espera a que todos
los bloques terminen) — así el usuario puede abrir el editor y empezar
a revisar el principio de una transcripción larga mientras el resto
todavía se está procesando.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Callable

from app.core.logging import logger
from app.db.models import Segment, Video
from app.db.session import get_project_session
from app.engines.registry import registry
from app.services import ffmpeg_service
from app.services.history_service import log_history
from app.services.project_service import get_project_dir, touch_project

ProgressCallback = Callable[[float, str], None]

MODEL_SIZES = ["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"]

# Idiomas con diccionario integrado en pyspellchecker (Fase 6, corrector
# ortográfico). Si se pide un idioma fuera de esta lista, se cae a
# español por defecto en vez de fallar.
SPELLCHECK_LANGUAGES = {"es", "en", "fr", "de", "pt"}

# Videos más cortos que esto se transcriben de una sola vez — dividir en
# bloques solo vale la pena a partir de cierta duración (plan v1,
# sección 14: "procesar fragmentos de 5 a 15 minutos" para videos largos).
CHUNK_THRESHOLD_SECONDS = 15 * 60
DEFAULT_CHUNK_MINUTES = 10.0


def _segment_to_dict(s: Segment) -> dict:
    return {
        "id": s.id,
        "order_index": s.order_index,
        "start_time": s.start_time,
        "end_time": s.end_time,
        "text_original": s.text_original,
        "text_translated": s.text_translated,
        "is_manually_edited": s.is_manually_edited,
    }


def _persist_segments(session, video_id: int, raw_segments: list[dict], offset: float, engine_id: str, starting_index: int) -> None:
    """Guarda un lote de segmentos ya con sus timestamps corridos por
    `offset` (el punto donde arranca su bloque dentro del audio
    completo), y confirma (commit) de inmediato — esto es lo que permite
    la persistencia incremental bloque por bloque."""
    for i, seg in enumerate(raw_segments):
        words = seg.get("words") or []
        shifted_words = [
            {**w, "start": w["start"] + offset, "end": w["end"] + offset}
            for w in words
        ] if words else []

        session.add(Segment(
            video_id=video_id,
            order_index=starting_index + i,
            start_time=seg["start"] + offset,
            end_time=seg["end"] + offset,
            text_original=seg["text"],
            speech_engine_used=engine_id,
            words_json=json.dumps(shifted_words) if shifted_words else None,
        ))
    session.commit()


def transcribe_video(
    project_id: str,
    video_id: int,
    model_size: str,
    language: str | None,
    on_progress: ProgressCallback | None = None,
    chunk_minutes: float = DEFAULT_CHUNK_MINUTES,
    cpu_threads: int = 0,
) -> dict:
    if model_size not in MODEL_SIZES:
        raise ValueError(f"Tamaño de modelo inválido: '{model_size}'. Opciones: {', '.join(MODEL_SIZES)}")

    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado en el proyecto: {video_id}")

        if not video.audio_extracted_path or not Path(video.audio_extracted_path).exists():
            raise RuntimeError(
                "Este video todavía no tiene audio extraído. "
                "Usa el botón 'Extraer audio' antes de transcribir."
            )

        engine_id = f"faster-whisper-{model_size}"
        try:
            engine = registry.get_instance(engine_id)
        except KeyError as exc:
            raise ValueError(f"Motor no registrado para el tamaño '{model_size}'.") from exc

        if not engine.is_downloaded():
            raise RuntimeError(
                f"El modelo Whisper '{model_size}' no está descargado todavía. "
                "Descárgalo desde la sección de motores de IA en Home antes de transcribir."
            )

        duration = video.duration_seconds or 0.0
        use_chunking = duration > CHUNK_THRESHOLD_SECONDS

        # Una nueva transcripción reemplaza los segmentos anteriores de
        # este video. Se borra UNA vez al principio (no por bloque) para
        # poder ir insertando los nuevos de forma incremental sin perder
        # de vista qué es "lo viejo" a mitad de camino.
        session.query(Segment).filter(Segment.video_id == video_id).delete()
        session.commit()

        detected_language: str | None = None
        total_segments = 0

        if not use_chunking:
            if on_progress:
                on_progress(0, "Cargando modelo...")

            raw_segments = engine.transcribe(
                video.audio_extracted_path,
                language=language,
                on_progress=on_progress,
                cpu_threads=cpu_threads,
            )
            detected_language = getattr(engine, "last_detected_language", None)
            _persist_segments(session, video_id, raw_segments, offset=0.0, engine_id=engine_id, starting_index=0)
            total_segments = len(raw_segments)

        else:
            chunks_dir = project_dir / "media" / "transcribe_chunks" / str(video_id)
            if chunks_dir.exists():
                shutil.rmtree(chunks_dir)

            if on_progress:
                on_progress(0, f"Dividiendo audio en bloques de {chunk_minutes:.0f} min...")

            chunk_infos = ffmpeg_service.split_audio_into_chunks(
                video.audio_extracted_path, str(chunks_dir), chunk_minutes=chunk_minutes
            )
            total_chunks = len(chunk_infos)
            logger.info(f"Video {video_id}: transcribiendo en {total_chunks} bloques de {chunk_minutes:.0f} min.")

            for i, chunk in enumerate(chunk_infos):
                def chunk_progress(pct: float, msg: str, i: int = i, total_chunks: int = total_chunks) -> None:
                    if on_progress:
                        overall = (i + pct / 100) / total_chunks * 100
                        on_progress(overall, f"Bloque {i + 1}/{total_chunks}: {msg}")

                raw_segments = engine.transcribe(
                    chunk["path"],
                    language=language,
                    on_progress=chunk_progress,
                    cpu_threads=cpu_threads,
                )

                if language is None:
                    detected_language = getattr(engine, "last_detected_language", None) or detected_language

                # Persistencia incremental: este bloque queda guardado
                # apenas termina, sin esperar a los bloques siguientes.
                _persist_segments(
                    session, video_id, raw_segments,
                    offset=chunk["start_offset"], engine_id=engine_id, starting_index=total_segments,
                )
                total_segments += len(raw_segments)

            shutil.rmtree(chunks_dir, ignore_errors=True)

        if language is None and detected_language:
            video.detected_language = detected_language
        session.commit()
        touch_project(project_id)

        logger.info(
            f"Transcripción completada para video {video_id} en '{project_id}': "
            f"{total_segments} segmentos, idioma={detected_language or language}"
            + (f", {chunk_minutes:.0f} min/bloque" if use_chunking else "")
        )
        log_history(
            session, "transcription_run",
            f"Transcripción con modelo '{model_size}': {total_segments} segmentos "
            f"(idioma {detected_language or language or 'autodetectado'})"
            + (f", procesado en bloques de {chunk_minutes:.0f} min." if use_chunking else ".")
        )

        if on_progress:
            on_progress(100, "Transcripción completa.")

        return {
            "segment_count": total_segments,
            "detected_language": detected_language,
            "model_size": model_size,
            "chunked": use_chunking,
        }
    finally:
        session.close()


def list_segments(project_id: str, video_id: int) -> list[dict]:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        segments = (
            session.query(Segment)
            .filter(Segment.video_id == video_id)
            .order_by(Segment.order_index)
            .all()
        )
        return [_segment_to_dict(s) for s in segments]
    finally:
        session.close()


def save_segments(project_id: str, video_id: int, segments: list[dict]) -> dict:
    """
    Sincroniza la lista COMPLETA de segmentos de un video con lo que
    envía el editor (Fase 6). Un solo endpoint cubre todas las
    operaciones del editor porque todas terminan siendo "esta es la
    nueva lista de segmentos":
      - Editar texto -> mismo id, texto distinto.
      - Unir dos frases -> se envía un id menos (el resultado combinado
        queda con el id del primero).
      - Dividir una frase -> se envía un id de más, con id=None para el
        segmento nuevo.
      - Eliminar una frase -> se envía un id menos, sin reemplazo.
      - Buscar y reemplazar -> mismos ids, textos actualizados.

    Los segmentos cuyo texto cambió se marcan `is_manually_edited` y
    `translation_dirty` — esto alimenta el Cache Manager de la Fase 7
    (traducción), para que solo se re-traduzcan las líneas que
    realmente cambiaron.
    """
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        video = session.get(Video, video_id)
        if video is None:
            raise FileNotFoundError(f"Video no encontrado en el proyecto: {video_id}")

        existing = {
            s.id: s
            for s in session.query(Segment).filter(Segment.video_id == video_id).all()
        }
        incoming_ids = {s["id"] for s in segments if s.get("id") is not None}

        # Elimina los que ya no están en la lista recibida (unión o borrado).
        for seg_id, row in existing.items():
            if seg_id not in incoming_ids:
                session.delete(row)

        for i, s in enumerate(segments):
            seg_id = s.get("id")
            incoming_translated = s.get("text_translated")
            if seg_id is not None and seg_id in existing:
                row = existing[seg_id]
                if row.text_original != s["text_original"]:
                    row.is_manually_edited = True
                    row.translation_dirty = True
                    # El texto cambió: los timestamps por palabra
                    # originales ya no corresponden a este texto. El
                    # generador de subtítulos (Fase 9) cae a división
                    # proporcional por caracteres para esta línea.
                    row.words_json = None
                # Si el usuario edita la traducción a mano en el editor
                # bilingüe, esa corrección es autoritativa: ya no hace
                # falta re-traducir esa línea.
                if incoming_translated is not None and row.text_translated != incoming_translated:
                    row.translation_dirty = False
                row.start_time = s["start_time"]
                row.end_time = s["end_time"]
                row.text_original = s["text_original"]
                if incoming_translated is not None:
                    row.text_translated = incoming_translated
                row.order_index = i
            else:
                # Segmento nuevo (viene de una división / split).
                session.add(Segment(
                    video_id=video_id,
                    order_index=i,
                    start_time=s["start_time"],
                    end_time=s["end_time"],
                    text_original=s["text_original"],
                    text_translated=incoming_translated,
                    is_manually_edited=True,
                    translation_dirty=(incoming_translated is None),
                ))

        session.commit()
        touch_project(project_id)

        count = session.query(Segment).filter(Segment.video_id == video_id).count()
        logger.debug(f"Segmentos guardados para video {video_id} en '{project_id}': {count} en total.")
        log_history(session, "segments_edited", f"Edición manual de la transcripción: {count} segmentos.")
        return {"segment_count": count}
    finally:
        session.close()


def replace_in_segments(
    project_id: str,
    video_id: int,
    find: str,
    replace: str,
    case_sensitive: bool = False,
) -> dict:
    """Buscar y reemplazar sobre TODOS los segmentos de un video de una
    sola vez (plan v1, sección "5. Editor de transcripción")."""
    if not find:
        raise ValueError("El texto a buscar no puede estar vacío.")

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

        flags = 0 if case_sensitive else re.IGNORECASE
        pattern = re.compile(re.escape(find), flags)

        count = 0
        for s in segments:
            matches = len(pattern.findall(s.text_original))
            if matches:
                s.text_original = pattern.sub(replace, s.text_original)
                s.is_manually_edited = True
                s.translation_dirty = True
                count += matches

        session.commit()
        touch_project(project_id)
        logger.info(f"Reemplazo en video {video_id}: '{find}' -> '{replace}' ({count} ocurrencias)")
        log_history(
            session, "find_replace",
            f"Reemplazo '{find}' -> '{replace}': {count} ocurrencias en {len(segments)} segmentos."
        )

        return {
            "replacements": count,
            "segments": [_segment_to_dict(s) for s in segments],
        }
    finally:
        session.close()


def spellcheck_segments(project_id: str, video_id: int, language: str = "es") -> list[dict]:
    """
    Corrector ortográfico (plan v1, sección "5. Editor de transcripción").
    Usa pyspellchecker (offline, sin depender de ningún servicio de pago)
    y devuelve las palabras no reconocidas junto con hasta 5 sugerencias
    cada una, para que el editor las muestre en un panel lateral.
    """
    try:
        from spellchecker import SpellChecker
    except ImportError as exc:
        raise RuntimeError(
            "Falta la dependencia 'pyspellchecker'. Instala requirements.txt del backend."
        ) from exc

    lang = language if language in SPELLCHECK_LANGUAGES else "es"
    try:
        checker = SpellChecker(language=lang)
    except Exception:  # noqa: BLE001 - idioma sin diccionario integrado disponible
        return []

    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        segments = (
            session.query(Segment)
            .filter(Segment.video_id == video_id)
            .order_by(Segment.order_index)
            .all()
        )

        word_pattern = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ']+")
        issues: list[dict] = []

        for s in segments:
            words = word_pattern.findall(s.text_original)
            if not words:
                continue
            unknown = checker.unknown([w.lower() for w in words])
            seen_in_segment: set[str] = set()
            for w in words:
                lw = w.lower()
                if lw in unknown and lw not in seen_in_segment:
                    seen_in_segment.add(lw)
                    suggestions = list(checker.candidates(lw) or [])[:5]
                    issues.append({
                        "segment_id": s.id,
                        "word": w,
                        "suggestions": suggestions,
                    })

        return issues
    finally:
        session.close()
