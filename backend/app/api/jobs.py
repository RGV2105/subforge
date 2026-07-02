"""
Endpoint genérico de estado de jobs — funciona para cualquier tipo de
tarea en background (descarga de modelo, extracción de audio,
transcripción, etc.), ya que todos comparten el mismo JobManager.

El frontend usa principalmente el WebSocket (/ws/jobs/{job_id}) para
progreso en vivo; este endpoint REST es un respaldo útil para consultar
el estado puntual sin mantener una conexión abierta.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.queue.job_manager import job_manager

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}")
def get_job_status(job_id: str):
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    return {
        "id": job.id,
        "kind": job.kind,
        "status": job.status.value,
        "progress": job.progress,
        "message": job.message,
        "result": job.result,
        "error": job.error,
    }
