"""
Endpoints relacionados con el Plugin Registry — lo que consume la pestaña
"Gestor de modelos IA" del frontend.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.gpu import detect_gpu
from app.engines.base import EngineCategory
from app.engines.registry import registry
from app.queue.job_manager import job_manager

router = APIRouter(prefix="/api/engines", tags=["engines"])


@router.get("")
def list_engines(category: EngineCategory | None = None):
    items = []
    for meta in registry.list_engines(category=category):
        try:
            instance = registry.get_instance(meta.engine_id)
            status = instance.status()
            resources = instance.estimate_resources().__dict__
        except Exception:
            status = "error"
            resources = None

        items.append({
            "engine_id": meta.engine_id,
            "display_name": meta.display_name,
            "category": meta.category.value,
            "description": meta.description,
            "status": status,
            "resources": resources,
        })
    return {"engines": items}


@router.get("/gpu")
def gpu_status():
    return detect_gpu().to_dict()


@router.post("/{engine_id}/download")
def download_engine(engine_id: str):
    try:
        instance = registry.get_instance(engine_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Motor no encontrado: {engine_id}")

    job = job_manager.create(kind=f"download:{engine_id}")

    def task(on_progress):
        instance.download(on_progress=on_progress)
        return {"engine_id": engine_id}

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}


@router.delete("/{engine_id}")
def delete_engine_weights(engine_id: str):
    # Fase 1: placeholder. La eliminación real de pesos en disco se
    # implementa junto con el Gestor de modelos IA (Fase 13 del plan).
    raise HTTPException(status_code=501, detail="Eliminar modelos aún no implementado (Fase 13).")
