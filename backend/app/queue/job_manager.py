"""
Gestor de trabajos (jobs) en background.

Versión mínima para la Fase 1: ejecuta funciones en un hilo aparte y
permite consultar/emitir progreso vía WebSocket. En fases posteriores
(Fase 12, "Procesamiento por lotes") esto se amplía con persistencia en
SQLite, pausa/reanudación y cola FIFO multi-video.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from app.core.logging import logger


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class Job:
    id: str
    kind: str
    status: JobStatus = JobStatus.PENDING
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: str | None = None
    listeners: list[Callable[["Job"], None]] = field(default_factory=list)

    def emit(self) -> None:
        for listener in list(self.listeners):
            try:
                listener(self)
            except Exception:  # noqa: BLE001
                logger.exception("Error notificando a un listener de job")


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, kind: str) -> Job:
        job = Job(id=str(uuid.uuid4()), kind=kind)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def run_in_background(self, job: Job, fn: Callable[[Callable[[float, str], None]], Any]) -> None:
        def _target() -> None:
            job.status = JobStatus.RUNNING
            job.emit()
            try:
                def on_progress(pct: float, msg: str) -> None:
                    job.progress = pct
                    job.message = msg
                    job.emit()

                result = fn(on_progress)
                job.result = result
                job.status = JobStatus.COMPLETED
                job.progress = 100.0
            except Exception as exc:  # noqa: BLE001
                logger.exception(f"Job {job.id} ({job.kind}) falló")
                job.status = JobStatus.ERROR
                job.error = str(exc)
            job.emit()

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()


job_manager = JobManager()
