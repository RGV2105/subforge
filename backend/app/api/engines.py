"""
Endpoints relacionados con el Plugin Registry — lo que consume la
pantalla "Gestor de modelos IA" del frontend (Fase 13 del plan).
"""
from __future__ import annotations

import shutil

from fastapi import APIRouter, HTTPException

from app.core.gpu import detect_gpu
from app.engines.base import EngineCategory, get_dir_size_bytes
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

            actual_disk_bytes = None
            if instance.is_downloaded():
                model_dir = instance.get_model_dir()
                if model_dir is not None:
                    actual_disk_bytes = get_dir_size_bytes(model_dir)
        except Exception:
            status = "error"
            resources = None
            actual_disk_bytes = None

        items.append({
            "engine_id": meta.engine_id,
            "display_name": meta.display_name,
            "category": meta.category.value,
            "description": meta.description,
            "status": status,
            "resources": resources,
            "actual_disk_bytes": actual_disk_bytes,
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
    """
    Elimina del disco los pesos ya descargados de un motor (Fase 13).
    No afecta a otros motores — cada uno tiene su propia carpeta.
    """
    try:
        instance = registry.get_instance(engine_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Motor no encontrado: {engine_id}")

    if not instance.is_downloaded():
        raise HTTPException(status_code=400, detail=f"El motor '{engine_id}' no está descargado.")

    model_dir = instance.get_model_dir()
    if model_dir is None:
        raise HTTPException(
            status_code=400,
            detail=f"El motor '{engine_id}' no gestiona una carpeta de modelo propia (no se puede eliminar así).",
        )

    if instance.is_loaded:
        instance.unload()

    shutil.rmtree(model_dir, ignore_errors=True)
    return {"deleted": True}


@router.post("/{engine_id}/benchmark")
def benchmark_engine(engine_id: str):
    """
    Corre una inferencia mínima de referencia y mide cuánto tarda en el
    hardware actual — la "Probar velocidad" del Gestor de modelos IA.
    Se ejecuta como job en background porque puede incluir cargar el
    modelo en memoria la primera vez, lo cual no es instantáneo.
    """
    try:
        instance = registry.get_instance(engine_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Motor no encontrado: {engine_id}")

    if not instance.is_downloaded():
        raise HTTPException(status_code=400, detail=f"El motor '{engine_id}' no está descargado todavía.")

    job = job_manager.create(kind=f"benchmark:{engine_id}")

    def task(on_progress):
        on_progress(0, "Cargando modelo y ejecutando prueba de referencia...")
        try:
            result = instance.benchmark()
        except NotImplementedError as exc:
            raise RuntimeError(str(exc))
        on_progress(100, "Prueba completa.")
        return result

    job_manager.run_in_background(job, task)
    return {"job_id": job.id}
