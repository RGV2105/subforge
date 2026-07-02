"""
Punto de entrada del backend SubForge.

Electron lanza este proceso (empaquetado con PyInstaller en producción) y
le habla por HTTP/WebSocket en 127.0.0.1. Nunca se expone a la red externa.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import engines, jobs, media, projects, transcription, translation, ws
from app.core.config import get_settings
from app.core.gpu import detect_gpu
from app.core.logging import logger, setup_logging
from app.engines.registry import registry
from app.services import ffmpeg_service

setup_logging()

app = FastAPI(title="SubForge Backend", version="0.1.0")

# El frontend Electron carga contenido local (file:// o localhost:PORT del
# dev server de Vite), así que restringimos CORS a orígenes locales.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "file://"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(engines.router)
app.include_router(projects.router)
app.include_router(media.router)
app.include_router(transcription.router)
app.include_router(translation.router)
app.include_router(jobs.router)
app.include_router(ws.router)


@app.on_event("startup")
def on_startup() -> None:
    settings = get_settings()
    gpu = detect_gpu()
    engine_count = len(registry.list_engines())
    logger.info(f"SubForge Backend iniciado. Datos en: {settings.data_dir}")
    logger.info(f"GPU detectada: {gpu.device} ({gpu.name or 'sin nombre'})")
    logger.info(f"Motores registrados: {engine_count}")


@app.get("/api/health")
def health():
    """Usado por Electron para saber si el backend ya está listo antes de
    mostrar la ventana principal."""
    return {
        "status": "ok",
        "gpu": detect_gpu().to_dict(),
        "engines_registered": len(registry.list_engines()),
        "ffmpeg_available": ffmpeg_service.is_available(),
    }


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=False)
