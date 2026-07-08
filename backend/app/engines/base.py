"""
Interfaces base para el sistema de plugins de motores de IA.

Toda la app depende ÚNICAMENTE de estas interfaces, nunca de una librería
concreta (faster_whisper, transformers, paddleocr...). Así, agregar un
motor nuevo en el futuro es escribir una clase nueva que implemente la
interfaz correspondiente y registrarla — sin tocar el resto del código.

Categorías de motor (EngineCategory) vistas en el plan:
  speech        -> Faster-Whisper, Whisper.cpp
  translation   -> NLLB-200, M2M100, MarianMT, Argos
  ocr           -> PaddleOCR, EasyOCR
  tts           -> Piper, Coqui TTS
  diarization   -> pyannote.audio
  denoise       -> noisereduce, Demucs
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Protocol


class EngineCategory(str, Enum):
    SPEECH = "speech"
    TRANSLATION = "translation"
    OCR = "ocr"
    TTS = "tts"
    DIARIZATION = "diarization"
    DENOISE = "denoise"


class EngineStatus(str, Enum):
    NOT_DOWNLOADED = "not_downloaded"
    DOWNLOADING = "downloading"
    READY = "ready"
    LOADED = "loaded"       # descargado Y actualmente en memoria
    ERROR = "error"


@dataclass
class ResourceEstimate:
    """Estimación de recursos que necesita un motor, usada por la UI
    (Gestor de modelos IA) para orientar al usuario antes de descargar."""
    disk_mb: int
    ram_mb: int
    vram_mb: int | None  # None si el motor no necesita/soporta GPU
    relative_speed: str  # descripción humana: "rápido", "medio", "lento"
    relative_accuracy: str  # "básica", "buena", "muy alta"


ProgressCallback = Callable[[float, str], None]
"""Callback de progreso: (porcentaje 0-100, mensaje corto)."""


class AIEngine(ABC):
    """Interfaz mínima común a TODOS los motores, sea cual sea su categoría."""

    #: Identificador único y estable, ej. "faster-whisper", "nllb-200-distilled-600m"
    engine_id: str
    #: Nombre legible para mostrar en la UI
    display_name: str
    category: EngineCategory

    def __init__(self) -> None:
        self._loaded = False

    @abstractmethod
    def is_downloaded(self) -> bool:
        """¿Ya existen los pesos del modelo en disco?"""

    @abstractmethod
    def download(self, on_progress: ProgressCallback | None = None) -> None:
        """Descarga el modelo a la carpeta de modelos configurada."""

    @abstractmethod
    def load(self) -> None:
        """Carga el modelo en memoria (RAM/VRAM). Debe ser idempotente."""

    @abstractmethod
    def unload(self) -> None:
        """Libera el modelo de memoria."""

    @abstractmethod
    def estimate_resources(self) -> ResourceEstimate:
        """Metadata estática usada por el Gestor de modelos IA."""

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def status(self) -> EngineStatus:
        if self._loaded:
            return EngineStatus.LOADED
        if self.is_downloaded():
            return EngineStatus.READY
        return EngineStatus.NOT_DOWNLOADED

    def get_model_dir(self):
        """
        Carpeta en disco donde este motor guarda sus pesos, si aplica.
        Usado por el Gestor de modelos IA (Fase 13) para calcular el
        espacio REAL ocupado (en vez de solo la estimación estática de
        `estimate_resources()`) y para poder eliminarlo. `None` si el
        motor no gestiona una carpeta propia.
        """
        return None

    def benchmark(self) -> dict:
        """
        Corre una inferencia mínima de referencia y devuelve el tiempo
        que tardó, para que el Gestor de modelos IA pueda mostrar
        "Probar velocidad" con un número real medido en el hardware del
        usuario, en vez de solo la estimación textual ("rápido"/"lento").
        Cada motor concreto implementa la suya; por defecto, no soportado.
        """
        raise NotImplementedError(f"El motor '{self.engine_id}' no implementa benchmark().")


class SpeechEngine(AIEngine):
    """Motores de voz a texto (transcripción)."""
    category = EngineCategory.SPEECH

    @abstractmethod
    def transcribe(
        self,
        audio_path: str,
        language: str | None,
        on_progress: ProgressCallback | None = None,
    ) -> list[dict[str, Any]]:
        """
        Devuelve una lista de segmentos:
        [{"start": float, "end": float, "text": str, "words": [...]}, ...]
        `words` incluye timestamps por palabra cuando el motor lo soporta,
        usados luego por el divisor inteligente de subtítulos.
        """


class TranslationEngine(AIEngine):
    """Motores de traducción de texto."""
    category = EngineCategory.TRANSLATION

    @abstractmethod
    def supported_languages(self) -> list[str]:
        """Códigos de idioma soportados (ISO 639-1/639-3 según el motor)."""

    @abstractmethod
    def translate(
        self,
        texts: list[str],
        source_lang: str,
        target_lang: str,
        on_progress: ProgressCallback | None = None,
    ) -> list[str]:
        """Traduce una lista de líneas, preservando el orden 1:1."""


class OCREngine(AIEngine):
    """Motores de reconocimiento de texto en frames de video."""
    category = EngineCategory.OCR

    @abstractmethod
    def extract_text(
        self,
        frame_path: str,
        languages: list[str],
    ) -> list[dict[str, Any]]:
        """
        Devuelve detecciones: [{"text": str, "bbox": [x,y,w,h], "confidence": float}, ...]
        """


class TTSEngine(AIEngine):
    """Motores de texto a voz (doblaje / narración, funciones futuras)."""
    category = EngineCategory.TTS

    @abstractmethod
    def synthesize(self, text: str, voice: str, output_path: str) -> None:
        ...


@dataclass
class EngineMetadata:
    """Descripción ligera de un motor, para listarlo sin instanciarlo/cargarlo."""
    engine_id: str
    display_name: str
    category: EngineCategory
    factory: Callable[[], AIEngine]
    description: str = ""


def get_dir_size_bytes(path) -> int:
    """
    Tamaño real en disco de una carpeta (recursivo), usado por el
    Gestor de modelos IA (Fase 13) para mostrar el espacio REAL que
    ocupa un modelo ya descargado, en vez de solo la estimación estática
    de `estimate_resources()`.
    """
    from pathlib import Path as _Path

    p = _Path(path) if path else None
    if p is None or not p.exists():
        return 0
    total = 0
    for f in p.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total
