"""
Procesamiento por lotes (Fase 12 del plan).

Permite encolar varios videos de un proyecto para procesarlos
automáticamente en secuencia, aplicando la misma serie de pasos a cada
uno (por ejemplo: extraer audio -> transcribir -> traducir -> exportar).

La cola se persiste en la base de datos del proyecto, así que sobrevive
a cerrar y reabrir la aplicación. Las banderas de pausa/cancelación
viven solo en memoria del proceso backend (no tendría sentido
persistirlas: si el backend se reinicia, cualquier hilo en curso ya se
perdió de todas formas) — al reabrir la app, una cola que quedó
"running" simplemente no tiene un hilo activo; el usuario la reanuda
manualmente con "Reanudar", que además reencola cualquier video que
haya quedado a medio procesar.
"""
from __future__ import annotations

import json
import threading
from typing import Callable

from app.core.logging import logger
from app.db.models import BatchQueue, BatchQueueItem
from app.db.session import get_project_session
from app.services import export_service, media_service, subtitle_service, transcription_service, translation_service
from app.services.history_service import log_history
from app.services.project_service import get_project_dir, touch_project

ProgressCallback = Callable[[float, str], None]

VALID_STEPS = ["extract_audio", "transcribe", "translate", "export_subtitles", "export_video"]

_control_flags: dict[int, dict[str, bool]] = {}


def _queue_to_dict(session, queue: BatchQueue) -> dict:
    items = (
        session.query(BatchQueueItem)
        .filter(BatchQueueItem.queue_id == queue.id)
        .order_by(BatchQueueItem.order_index)
        .all()
    )
    return {
        "id": queue.id,
        "name": queue.name,
        "steps": json.loads(queue.steps_json),
        "config": json.loads(queue.config_json),
        "status": queue.status,
        "items": [
            {
                "id": it.id,
                "video_id": it.video_id,
                "order_index": it.order_index,
                "status": it.status,
                "current_step": it.current_step,
                "error": it.error,
            }
            for it in items
        ],
    }


def create_queue(project_id: str, name: str, video_ids: list[int], steps: list[str], config: dict) -> dict:
    for step in steps:
        if step not in VALID_STEPS:
            raise ValueError(f"Paso inválido: '{step}'. Opciones: {', '.join(VALID_STEPS)}")
    if not video_ids:
        raise ValueError("La cola necesita al menos un video.")
    if not steps:
        raise ValueError("La cola necesita al menos un paso a ejecutar.")

    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        queue = BatchQueue(
            name=name,
            steps_json=json.dumps(steps),
            config_json=json.dumps(config),
            status="pending",
        )
        session.add(queue)
        session.commit()
        session.refresh(queue)

        for i, video_id in enumerate(video_ids):
            session.add(BatchQueueItem(queue_id=queue.id, video_id=video_id, order_index=i, status="pending"))
        session.commit()

        touch_project(project_id)
        logger.info(f"Cola de lotes creada: '{name}' ({len(video_ids)} videos, pasos={steps})")
        return _queue_to_dict(session, queue)
    finally:
        session.close()


def list_queues(project_id: str) -> list[dict]:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        queues = session.query(BatchQueue).order_by(BatchQueue.created_at.desc()).all()
        return [_queue_to_dict(session, q) for q in queues]
    finally:
        session.close()


def get_queue(project_id: str, queue_id: int) -> dict:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        queue = session.get(BatchQueue, queue_id)
        if queue is None:
            raise FileNotFoundError(f"Cola no encontrada: {queue_id}")
        return _queue_to_dict(session, queue)
    finally:
        session.close()


def delete_queue(project_id: str, queue_id: int) -> None:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        session.query(BatchQueueItem).filter(BatchQueueItem.queue_id == queue_id).delete()
        queue = session.get(BatchQueue, queue_id)
        if queue is None:
            raise FileNotFoundError(f"Cola no encontrada: {queue_id}")
        session.delete(queue)
        session.commit()
    finally:
        session.close()
    _control_flags.pop(queue_id, None)


def _run_step(project_id: str, video_id: int, step: str, config: dict) -> None:
    if step == "extract_audio":
        media_service.extract_audio_for_video(
            project_id, video_id,
            sample_rate=config.get("sample_rate", 16000),
            channels=config.get("channels", 1),
        )
    elif step == "transcribe":
        transcription_service.transcribe_video(
            project_id, video_id,
            model_size=config.get("model_size", "small"),
            language=config.get("language"),
            chunk_minutes=config.get("chunk_minutes", 10.0),
            cpu_threads=config.get("cpu_threads", 0),
        )
    elif step == "translate":
        translation_service.translate_video(
            project_id, video_id,
            engine_id=config.get("translation_engine_id", "nllb-200-distilled-600m"),
            source_language=config.get("source_language", "es"),
            target_language=config.get("target_language", "en"),
            only_dirty=True,
        )
    elif step == "export_subtitles":
        subtitle_service.export_subtitles(
            project_id, video_id,
            format=config.get("subtitle_format", "srt"),
            source=config.get("subtitle_source", "original"),
            include_ocr=config.get("include_ocr", False),
        )
    elif step == "export_video":
        export_service.export_video_with_subtitles(
            project_id, video_id,
            encoder=config.get("encoder", "libx264"),
            quality=config.get("quality", "medium"),
            resolution=config.get("resolution"),
            source=config.get("subtitle_source", "original"),
            include_ocr=config.get("include_ocr", False),
        )
    else:
        raise ValueError(f"Paso desconocido: {step}")


def _set_queue_status(project_dir, queue_id: int, status: str) -> None:
    session = get_project_session(project_dir)
    try:
        queue = session.get(BatchQueue, queue_id)
        if queue:
            queue.status = status
            session.commit()
    finally:
        session.close()


def _worker(project_id: str, queue_id: int) -> None:
    project_dir = get_project_dir(project_id)

    while True:
        flags = _control_flags.get(queue_id, {})
        if flags.get("cancel"):
            _set_queue_status(project_dir, queue_id, "cancelled")
            return
        if flags.get("pause"):
            _set_queue_status(project_dir, queue_id, "paused")
            return

        session = get_project_session(project_dir)
        try:
            queue = session.get(BatchQueue, queue_id)
            if queue is None:
                return
            steps: list[str] = json.loads(queue.steps_json)
            config: dict = json.loads(queue.config_json)

            next_item = (
                session.query(BatchQueueItem)
                .filter(BatchQueueItem.queue_id == queue_id, BatchQueueItem.status == "pending")
                .order_by(BatchQueueItem.order_index)
                .first()
            )
            if next_item is None:
                queue.status = "completed"
                session.commit()
                touch_project(project_id)
                log_history(session, "batch_completed", f"Cola '{queue.name}' completada.")
                return

            next_item.status = "processing"
            session.commit()
            video_id = next_item.video_id
            item_id = next_item.id
        finally:
            session.close()

        interrupted = False
        try:
            for step in steps:
                flags = _control_flags.get(queue_id, {})
                if flags.get("cancel") or flags.get("pause"):
                    interrupted = True
                    break

                session = get_project_session(project_dir)
                try:
                    item = session.get(BatchQueueItem, item_id)
                    item.current_step = step
                    session.commit()
                finally:
                    session.close()

                _run_step(project_id, video_id, step, config)

            session = get_project_session(project_dir)
            try:
                item = session.get(BatchQueueItem, item_id)
                if interrupted:
                    item.status = "pending"
                    item.current_step = None
                else:
                    item.status = "completed"
                    item.current_step = None
                session.commit()
            finally:
                session.close()

        except Exception as exc:  # noqa: BLE001
            logger.exception(f"Error procesando video {video_id} en la cola {queue_id}")
            session = get_project_session(project_dir)
            try:
                item = session.get(BatchQueueItem, item_id)
                item.status = "error"
                item.error = str(exc)
                item.current_step = None
                session.commit()
            finally:
                session.close()


def start_queue(project_id: str, queue_id: int) -> None:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        queue = session.get(BatchQueue, queue_id)
        if queue is None:
            raise FileNotFoundError(f"Cola no encontrada: {queue_id}")
        queue.status = "running"
        session.commit()
    finally:
        session.close()

    _control_flags[queue_id] = {"pause": False, "cancel": False}
    thread = threading.Thread(target=_worker, args=(project_id, queue_id), daemon=True)
    thread.start()


def resume_queue(project_id: str, queue_id: int) -> None:
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        queue = session.get(BatchQueue, queue_id)
        if queue is None:
            raise FileNotFoundError(f"Cola no encontrada: {queue_id}")
        session.query(BatchQueueItem).filter(
            BatchQueueItem.queue_id == queue_id, BatchQueueItem.status == "processing"
        ).update({"status": "pending", "current_step": None})
        queue.status = "running"
        session.commit()
    finally:
        session.close()

    _control_flags[queue_id] = {"pause": False, "cancel": False}
    thread = threading.Thread(target=_worker, args=(project_id, queue_id), daemon=True)
    thread.start()


def pause_queue(queue_id: int) -> None:
    _control_flags.setdefault(queue_id, {"pause": False, "cancel": False})["pause"] = True


def cancel_queue(queue_id: int) -> None:
    _control_flags.setdefault(queue_id, {"pause": False, "cancel": False})["cancel"] = True
