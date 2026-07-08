"""
Plugin de Faster-Whisper (CTranslate2) para transcripción de voz.

Los imports de `faster_whisper` son perezosos (dentro de los métodos, no
a nivel de módulo) para que el registry pueda listar este motor y
reportar "no instalado" incluso en una máquina donde `faster-whisper`
todavía no está instalado — el registro no debe fallar por eso.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.gpu import detect_gpu
from app.core.logging import logger
from app.engines.base import ProgressCallback, ResourceEstimate, SpeechEngine

# Tamaños soportados y su estimación aproximada de recursos, usada por el
# Gestor de modelos IA para orientar al usuario sin tener que descargar
# nada primero.
MODEL_SIZE_INFO: dict[str, ResourceEstimate] = {
    "tiny":   ResourceEstimate(disk_mb=75,   ram_mb=1000, vram_mb=1000, relative_speed="muy rápido", relative_accuracy="básica"),
    "base":   ResourceEstimate(disk_mb=145,  ram_mb=1200, vram_mb=1200, relative_speed="rápido",      relative_accuracy="aceptable"),
    "small":  ResourceEstimate(disk_mb=480,  ram_mb=2500, vram_mb=2500, relative_speed="medio",       relative_accuracy="buena"),
    "medium": ResourceEstimate(disk_mb=1500, ram_mb=5000, vram_mb=5000, relative_speed="medio-lento", relative_accuracy="muy buena"),
    "large-v3": ResourceEstimate(disk_mb=3100, ram_mb=10000, vram_mb=10000, relative_speed="lento", relative_accuracy="máxima"),
    "large-v3-turbo": ResourceEstimate(disk_mb=1600, ram_mb=6000, vram_mb=6000, relative_speed="medio", relative_accuracy="muy alta"),
}


class FasterWhisperEngine(SpeechEngine):
    def __init__(self, model_size: str = "small") -> None:
        super().__init__()
        if model_size not in MODEL_SIZE_INFO:
            raise ValueError(f"Tamaño de modelo desconocido: {model_size}")
        self.model_size = model_size
        # Cada tamaño es su propio "motor" a efectos del registry (ver
        # engines/registry.py), asi que engine_id/display_name se fijan
        # por instancia en vez de ser un atributo de clase fijo.
        self.engine_id = f"faster-whisper-{model_size}"
        self.display_name = f"Faster-Whisper ({model_size})"
        self._model = None  # instancia de WhisperModel, cargada de forma perezosa

        # Ultimo idioma detectado automaticamente (si language=None al
        # transcribir). media_service lo lee tras cada llamada para
        # guardarlo en el registro del video.
        self.last_detected_language: str | None = None
        self.last_language_probability: float | None = None

    # ------------------------------------------------------------------
    # Ciclo de vida del modelo
    # ------------------------------------------------------------------
    def _model_dir(self) -> Path:
        settings = get_settings()
        return settings.models_dir / "whisper" / self.model_size

    def is_downloaded(self) -> bool:
        model_dir = self._model_dir()
        # faster-whisper/ctranslate2 marca la descarga completa con model.bin
        return (model_dir / "model.bin").exists()

    def download(self, on_progress: ProgressCallback | None = None) -> None:
        """
        Descarga el modelo usando huggingface_hub (dependencia de faster-whisper)
        hacia la carpeta local de modelos, para poder reutilizarlo offline luego.
        """
        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'huggingface_hub' (viene con faster-whisper). "
                "Instala requirements.txt del backend."
            ) from exc

        repo_id = f"Systran/faster-whisper-{self.model_size}"
        target_dir = self._model_dir()
        target_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Descargando modelo Whisper '{self.model_size}' desde {repo_id}...")
        if on_progress:
            on_progress(0, f"Iniciando descarga de {self.model_size}...")

        snapshot_download(repo_id=repo_id, local_dir=str(target_dir))

        if on_progress:
            on_progress(100, "Descarga completa.")
        logger.info(f"Modelo Whisper '{self.model_size}' descargado en {target_dir}")

    def load(self, cpu_threads: int = 0) -> None:
        if self._loaded:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'faster-whisper'. Instala requirements.txt del backend."
            ) from exc

        if not self.is_downloaded():
            raise RuntimeError(
                f"El modelo '{self.model_size}' no está descargado. "
                "Descárgalo desde el Gestor de modelos IA primero."
            )

        gpu = detect_gpu()
        device = "cuda" if gpu.device == "cuda" else "cpu"
        compute_type = "float16" if device == "cuda" else "int8"

        logger.info(
            f"Cargando Faster-Whisper '{self.model_size}' en {device} ({compute_type}), "
            f"cpu_threads={'auto' if cpu_threads == 0 else cpu_threads}..."
        )
        self._model = WhisperModel(
            str(self._model_dir()),
            device=device,
            compute_type=compute_type,
            cpu_threads=cpu_threads,
        )
        self._loaded = True
        logger.info("Faster-Whisper cargado correctamente.")

    def unload(self) -> None:
        self._model = None
        self._loaded = False
        logger.info("Faster-Whisper liberado de memoria.")

    def estimate_resources(self) -> ResourceEstimate:
        return MODEL_SIZE_INFO[self.model_size]

    def get_model_dir(self):
        return self._model_dir()

    def benchmark(self) -> dict:
        """
        Genera ~3 segundos de silencio (WAV puro, sin depender de FFmpeg)
        y mide cuánto tarda el motor en "transcribirlo" — no importa que
        no haya voz real, lo que se mide es el tiempo de inferencia del
        modelo cargado en el hardware actual.
        """
        import tempfile
        import time
        import wave

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

        with wave.open(tmp_path, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(16000)
            wav_file.writeframes(b"\x00\x00" * 16000 * 3)  # 3 segundos de silencio

        try:
            start = time.perf_counter()
            self.transcribe(tmp_path, language="en")
            elapsed = time.perf_counter() - start
        finally:
            Path(tmp_path).unlink(missing_ok=True)

        return {
            "elapsed_seconds": round(elapsed, 2),
            "detail": f"Transcribió 3s de audio de referencia en {elapsed:.2f}s",
        }

    # ------------------------------------------------------------------
    # Transcripción
    # ------------------------------------------------------------------
    def transcribe(
        self,
        audio_path: str,
        language: str | None,
        on_progress: ProgressCallback | None = None,
        cpu_threads: int = 0,
    ) -> list[dict[str, Any]]:
        if not self._loaded:
            self.load(cpu_threads=cpu_threads)
        assert self._model is not None

        segments_iter, info = self._model.transcribe(
            audio_path,
            language=language,          # None => autodetección
            word_timestamps=True,       # necesario para el divisor inteligente de subtítulos
            vad_filter=True,            # filtra silencios automáticamente
        )

        results: list[dict[str, Any]] = []
        # faster-whisper no expone duración total de antemano de forma barata
        # aquí, así que reportamos progreso "por segmento procesado".
        for i, seg in enumerate(segments_iter):
            words = [
                {"start": w.start, "end": w.end, "word": w.word, "probability": w.probability}
                for w in (seg.words or [])
            ]
            results.append({
                "start": seg.start,
                "end": seg.end,
                "text": seg.text.strip(),
                "words": words,
            })
            if on_progress:
                on_progress(min(99, i), f"Procesando segmento {i + 1}...")

        if on_progress:
            on_progress(100, "Transcripción completa.")

        self.last_detected_language = info.language
        self.last_language_probability = info.language_probability

        logger.info(
            f"Transcripción terminada: idioma detectado={info.language} "
            f"(prob={info.language_probability:.2f}), {len(results)} segmentos."
        )
        return results
