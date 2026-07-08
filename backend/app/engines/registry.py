"""
Registro central de motores de IA (Plugin Registry).

Este módulo es el ÚNICO punto de la app que conoce la lista completa de
motores disponibles. El resto del backend (API, servicios) pide motores
por `engine_id` o por categoría, nunca importa un motor directamente.

Agregar un motor nuevo = añadir una línea en `_build_metadata()`.
"""
from __future__ import annotations

from app.core.logging import logger
from app.engines.base import AIEngine, EngineCategory, EngineMetadata


class EngineRegistry:
    def __init__(self) -> None:
        self._metadata: dict[str, EngineMetadata] = {}
        self._instances: dict[str, AIEngine] = {}
        self._register_builtin_engines()

    # ------------------------------------------------------------------
    # Registro
    # ------------------------------------------------------------------
    def register(self, metadata: EngineMetadata) -> None:
        if metadata.engine_id in self._metadata:
            logger.warning(f"Motor '{metadata.engine_id}' ya estaba registrado, sobreescribiendo.")
        self._metadata[metadata.engine_id] = metadata
        logger.debug(f"Motor registrado: {metadata.engine_id} ({metadata.category.value})")

    def _register_builtin_engines(self) -> None:
        # Import perezoso: si a algún motor le falta una dependencia pesada
        # (torch, paddleocr, etc.) que aún no está instalada, no debe tumbar
        # el arranque de toda la app — solo ese motor queda "no disponible".
        self._try_register_faster_whisper()
        self._try_register_nllb()
        self._try_register_easyocr()
        # Los siguientes motores se registran como stubs por ahora
        # (Fase 1 solo implementa Faster-Whisper de verdad; el resto llega
        # en fases posteriores según el plan, pero ya quedan "enchufables").

    def _try_register_faster_whisper(self) -> None:
        try:
            from app.engines.speech.faster_whisper_engine import MODEL_SIZE_INFO, FasterWhisperEngine
        except Exception as exc:  # noqa: BLE001 - queremos capturar cualquier fallo de import
            logger.warning(f"No se pudo registrar faster-whisper: {exc}")
            return

        # Cada tamaño de modelo (tiny/base/small/medium/large-v3/...) se
        # registra como un motor independiente, no como un parámetro
        # oculto — así el Gestor de modelos IA (Fase 13) puede mostrar,
        # descargar y gestionar cada uno por separado, tal como pide el
        # plan ("elegir modelo Whisper" con precisión/velocidad/RAM
        # visibles por tamaño).
        for size in MODEL_SIZE_INFO.keys():
            self.register(EngineMetadata(
                engine_id=f"faster-whisper-{size}",
                display_name=f"Faster-Whisper ({size})",
                category=EngineCategory.SPEECH,
                factory=lambda size=size: FasterWhisperEngine(model_size=size),
                description=f"Transcripción de voz a texto — tamaño '{size}'.",
            ))

    def _try_register_nllb(self) -> None:
        try:
            from app.engines.translation.nllb_engine import NLLBEngine
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"No se pudo registrar NLLB-200: {exc}")
            return

        self.register(EngineMetadata(
            engine_id="nllb-200-distilled-600m",
            display_name="NLLB-200 (600M, distilled)",
            category=EngineCategory.TRANSLATION,
            factory=lambda: NLLBEngine(),
            description="Traducción de texto de amplia cobertura multilingüe (Meta AI), corre en CPU o GPU.",
        ))

    def _try_register_easyocr(self) -> None:
        try:
            from app.engines.ocr.easyocr_engine import EasyOCREngine
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"No se pudo registrar EasyOCR: {exc}")
            return

        self.register(EngineMetadata(
            engine_id="easyocr",
            display_name="EasyOCR",
            category=EngineCategory.OCR,
            factory=lambda: EasyOCREngine(),
            description="Reconocimiento de texto en pantalla (carteles, subtítulos incrustados, manga/anime), vía PyTorch.",
        ))

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    def list_engines(self, category: EngineCategory | None = None) -> list[EngineMetadata]:
        engines = list(self._metadata.values())
        if category:
            engines = [e for e in engines if e.category == category]
        return engines

    def get_metadata(self, engine_id: str) -> EngineMetadata:
        if engine_id not in self._metadata:
            raise KeyError(f"Motor desconocido: '{engine_id}'")
        return self._metadata[engine_id]

    def get_instance(self, engine_id: str) -> AIEngine:
        """Obtiene (creando si hace falta) la instancia singleton de un motor.
        No lo carga en memoria todavía — eso es responsabilidad de .load()."""
        if engine_id not in self._instances:
            metadata = self.get_metadata(engine_id)
            self._instances[engine_id] = metadata.factory()
        return self._instances[engine_id]

    def unload_all(self) -> None:
        for instance in self._instances.values():
            if instance.is_loaded:
                instance.unload()


# Singleton a nivel de módulo — un único registry por proceso backend.
registry = EngineRegistry()
