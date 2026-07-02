"""
WebSocket de progreso: el frontend se conecta a /ws/jobs/{job_id} y recibe
actualizaciones en tiempo real sin tener que hacer polling.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.queue.job_manager import job_manager

router = APIRouter()


@router.websocket("/ws/jobs/{job_id}")
async def job_progress_socket(websocket: WebSocket, job_id: str):
    await websocket.accept()

    job = job_manager.get(job_id)
    if job is None:
        await websocket.send_json({"error": "job no encontrado"})
        await websocket.close()
        return

    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def listener(updated_job) -> None:
        # Este callback corre en el hilo del job; empujamos el evento al
        # loop async de forma segura entre hilos.
        loop.call_soon_threadsafe(queue.put_nowait, {
            "status": updated_job.status.value,
            "progress": updated_job.progress,
            "message": updated_job.message,
            "error": updated_job.error,
        })

    job.listeners.append(listener)
    # Emitimos el estado actual inmediatamente al conectar.
    await websocket.send_json({
        "status": job.status.value,
        "progress": job.progress,
        "message": job.message,
        "error": job.error,
    })

    try:
        while True:
            update = await queue.get()
            await websocket.send_json(update)
            if update["status"] in ("completed", "error"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        if listener in job.listeners:
            job.listeners.remove(listener)
        await websocket.close()
