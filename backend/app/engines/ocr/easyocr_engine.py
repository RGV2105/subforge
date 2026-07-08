"""
Plugin de EasyOCR para reconocimiento de texto en frames de video —
Fase 8 del plan.

EasyOCR usa PyTorch como backend, la misma dependencia que ya trajo
NLLB-200 en la Fase 7 — no suma un framework de deep learning nuevo al
proyecto (a diferencia de PaddleOCR, que requeriría instalar
paddlepaddle además de torch). PaddleOCR queda arquitectónicamente
soportado (implementa la misma interfaz `OCREngine`) pero no
implementado todavía; agregarlo más adelante es un archivo nuevo +
una línea de registro, sin tocar el resto del código.

Import perezoso de `easyocr`, siguiendo el mismo patrón que los demás
motores: el registry puede listar este motor y reportar "no descargado"
sin que la librería (pesada) esté presente todavía.
"""
from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.core.gpu import detect_gpu
from app.core.logging import logger
from app.engines.base import OCREngine, ProgressCallback, ResourceEstimate

# EasyOCR usa sus propios códigos de idioma, casi todos iguales a
# ISO 639-1 salvo un par de excepciones (chino simplificado/tradicional).
# Traducimos desde los códigos simples que ya usa el resto de la app
# (Whisper, NLLB) para que el usuario no tenga que aprender un tercer
# esquema de códigos.
LANGUAGE_CODE_MAP: dict[str, str] = {
    "es": "es", "en": "en", "pt": "pt", "fr": "fr", "de": "de", "it": "it",
    "ja": "ja", "ko": "ko", "zh": "ch_sim",
}

# EasyOCR agrupa la mayoría de idiomas latinos bajo un único modelo de
# reconocimiento compartido, así que descargar este conjunto de una vez
# cubre el caso más común sin descargas repetidas. Japonés/coreano/chino
# usan modelos separados y se descargan la primera vez que se piden
# (sigue siendo 100% offline después de esa descarga inicial).
CURATED_DOWNLOAD_LANGUAGES = ["en", "es", "fr", "de", "it", "pt"]

RESOURCE_ESTIMATE = ResourceEstimate(
    disk_mb=200,
    ram_mb=1500,
    vram_mb=1500,
    relative_speed="medio",
    relative_accuracy="buena",
)


class EasyOCREngine(OCREngine):
    engine_id = "easyocr"
    display_name = "EasyOCR"

    def __init__(self) -> None:
        super().__init__()
        self._reader = None
        self._reader_languages: list[str] = []

    def _model_dir(self) -> Path:
        settings = get_settings()
        return settings.models_dir / "easyocr"

    def is_downloaded(self) -> bool:
        # El detector de texto (CRAFT) es compartido por todos los
        # idiomas y es lo primero que se descarga; su presencia es un
        # buen indicador de que el motor ya se usó/descargó al menos una vez.
        return (self._model_dir() / "craft_mlt_25k.pth").exists()

    def download(self, on_progress: ProgressCallback | None = None) -> None:
        try:
            import easyocr
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'easyocr'. Instala requirements.txt del backend."
            ) from exc

        model_dir = self._model_dir()
        model_dir.mkdir(parents=True, exist_ok=True)

        if on_progress:
            on_progress(0, "Descargando modelos base de EasyOCR (detector + idiomas comunes)...")

        # Instanciar el Reader ya dispara la descarga de los pesos
        # necesarios hacia `model_storage_directory`.
        easyocr.Reader(
            CURATED_DOWNLOAD_LANGUAGES,
            model_storage_directory=str(model_dir),
            download_enabled=True,
            gpu=False,
        )

        if on_progress:
            on_progress(100, "Descarga completa.")
        logger.info(f"EasyOCR (modelos base) descargado en {model_dir}")

    def load(self) -> None:
        # La carga real depende de qué idiomas se piden (EasyOCR fija los
        # idiomas al crear el Reader), así que ocurre de forma perezosa
        # dentro de extract_text() -> _get_reader().
        pass

    def unload(self) -> None:
        self._reader = None
        self._reader_languages = []
        self._loaded = False
        logger.info("EasyOCR liberado de memoria.")

    def estimate_resources(self) -> ResourceEstimate:
        return RESOURCE_ESTIMATE

    def get_model_dir(self):
        return self._model_dir()

    def benchmark(self) -> dict:
        """
        Genera una imagen simple en memoria (sin depender de un archivo
        de ejemplo externo) y mide cuánto tarda el motor en procesarla —
        el contenido no importa para el benchmark, solo el tiempo de
        inferencia real en el hardware actual.
        """
        import tempfile
        import time

        from PIL import Image, ImageDraw

        img = Image.new("RGB", (320, 120), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((10, 40), "Benchmark SubForge 123", fill=(0, 0, 0))

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name
        img.save(tmp_path)

        try:
            start = time.perf_counter()
            self.extract_text(tmp_path, languages=["en"])
            elapsed = time.perf_counter() - start
        finally:
            Path(tmp_path).unlink(missing_ok=True)

        return {
            "elapsed_seconds": round(elapsed, 2),
            "detail": f"Analizó una imagen de referencia en {elapsed:.2f}s",
        }

    def _get_reader(self, languages: list[str]):
        try:
            import easyocr
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'easyocr'. Instala requirements.txt del backend."
            ) from exc

        if not self.is_downloaded():
            raise RuntimeError(
                "EasyOCR no está descargado todavía. Descárgalo desde el Gestor de modelos IA / Home primero."
            )

        mapped = [LANGUAGE_CODE_MAP.get(lang, lang) for lang in languages]

        if self._reader is None or set(mapped) != set(self._reader_languages):
            gpu = detect_gpu()
            use_gpu = gpu.device == "cuda"
            logger.info(f"Cargando EasyOCR para idiomas {mapped} ({'GPU' if use_gpu else 'CPU'})...")
            self._reader = easyocr.Reader(
                mapped,
                model_storage_directory=str(self._model_dir()),
                download_enabled=True,
                gpu=use_gpu,
            )
            self._reader_languages = mapped
            self._loaded = True

        return self._reader

    def extract_text(self, frame_path: str, languages: list[str]) -> list[dict]:
        reader = self._get_reader(languages)
        raw_results = reader.readtext(frame_path)

        detections: list[dict] = []
        for bbox, text, confidence in raw_results:
            clean_text = text.strip()
            if not clean_text:
                continue
            xs = [point[0] for point in bbox]
            ys = [point[1] for point in bbox]
            detections.append({
                "text": clean_text,
                "bbox": [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)],
                "confidence": float(confidence),
            })
        return detections
