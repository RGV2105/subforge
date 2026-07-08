"""
Plugin de NLLB-200 (Meta AI) para traducción de texto — Fase 7 del plan.

Import perezoso de `transformers`/`torch`, siguiendo el mismo patrón que
Faster-Whisper (engines/speech/faster_whisper_engine.py): el registry
puede listar este motor y reportar "no descargado" sin que la librería
pesada esté presente todavía.

NLLB-200 usa códigos de idioma propios (FLORES-200, ej. "spa_Latn") en
vez de los códigos simples ISO 639-1 que ya usa el resto de la app
(Whisper, selects del frontend). `LANGUAGE_CODE_MAP` traduce entre
ambos — es un diccionario plano, así que agregar más idiomas más
adelante no requiere tocar el resto del código.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.gpu import detect_gpu
from app.core.logging import logger
from app.engines.base import ProgressCallback, ResourceEstimate, TranslationEngine

MODEL_REPO = "facebook/nllb-200-distilled-600M"

# Subconjunto curado de codigos FLORES-200, cubriendo los idiomas que ya
# aparecen en los selectores de idioma del frontend (Whisper). NLLB-200
# soporta bastante mas de 200 idiomas en total; se puede ampliar este
# mapa sin tocar el resto del motor.
LANGUAGE_CODE_MAP: dict[str, str] = {
    "es": "spa_Latn",
    "en": "eng_Latn",
    "pt": "por_Latn",
    "fr": "fra_Latn",
    "de": "deu_Latn",
    "it": "ita_Latn",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "zh": "zho_Hans",
    "ru": "rus_Cyrl",
    "ar": "arb_Arab",
    "nl": "nld_Latn",
    "pl": "pol_Latn",
    "tr": "tur_Latn",
    "hi": "hin_Deva",
}

RESOURCE_ESTIMATE = ResourceEstimate(
    disk_mb=2400,
    ram_mb=4000,
    vram_mb=4000,
    relative_speed="medio",
    relative_accuracy="muy buena",
)


class NLLBEngine(TranslationEngine):
    engine_id = "nllb-200-distilled-600m"
    display_name = "NLLB-200 (600M, distilled)"

    def __init__(self) -> None:
        super().__init__()
        self._model = None
        self._tokenizer = None
        self._device = "cpu"

    def _model_dir(self) -> Path:
        settings = get_settings()
        return settings.models_dir / "nllb-200-distilled-600m"

    def is_downloaded(self) -> bool:
        return (self._model_dir() / "config.json").exists()

    def download(self, on_progress: ProgressCallback | None = None) -> None:
        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'huggingface_hub' (viene con transformers). "
                "Instala requirements.txt del backend."
            ) from exc

        target_dir = self._model_dir()
        target_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Descargando NLLB-200 desde {MODEL_REPO} (~2.4GB)...")
        if on_progress:
            on_progress(0, "Iniciando descarga de NLLB-200 (~2.4GB, puede tardar varios minutos)...")

        snapshot_download(repo_id=MODEL_REPO, local_dir=str(target_dir))

        if on_progress:
            on_progress(100, "Descarga completa.")
        logger.info(f"NLLB-200 descargado en {target_dir}")

    def load(self) -> None:
        if self._loaded:
            return
        try:
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        except ImportError as exc:
            raise RuntimeError(
                "Falta la dependencia 'transformers' (y 'torch'). Instala requirements.txt del backend."
            ) from exc

        if not self.is_downloaded():
            raise RuntimeError(
                "NLLB-200 no está descargado. Descárgalo desde el Gestor de modelos IA / Home primero."
            )

        gpu = detect_gpu()
        self._device = "cuda" if gpu.device == "cuda" else "cpu"

        logger.info(f"Cargando NLLB-200 en {self._device}...")
        self._tokenizer = AutoTokenizer.from_pretrained(str(self._model_dir()))
        self._model = AutoModelForSeq2SeqLM.from_pretrained(str(self._model_dir())).to(self._device)
        self._loaded = True
        logger.info("NLLB-200 cargado correctamente.")

    def unload(self) -> None:
        self._model = None
        self._tokenizer = None
        self._loaded = False
        logger.info("NLLB-200 liberado de memoria.")

    def estimate_resources(self) -> ResourceEstimate:
        return RESOURCE_ESTIMATE

    def get_model_dir(self):
        return self._model_dir()

    def benchmark(self) -> dict:
        import time

        start = time.perf_counter()
        self.translate(["Hola, ¿cómo estás? Esta es una frase de referencia."], source_lang="es", target_lang="en")
        elapsed = time.perf_counter() - start

        return {
            "elapsed_seconds": round(elapsed, 2),
            "detail": f"Tradujo una frase de referencia en {elapsed:.2f}s",
        }

    def supported_languages(self) -> list[str]:
        return sorted(LANGUAGE_CODE_MAP.keys())

    def translate(
        self,
        texts: list[str],
        source_lang: str,
        target_lang: str,
        on_progress: ProgressCallback | None = None,
    ) -> list[str]:
        if not self._loaded:
            self.load()
        assert self._model is not None and self._tokenizer is not None

        src_code = LANGUAGE_CODE_MAP.get(source_lang)
        tgt_code = LANGUAGE_CODE_MAP.get(target_lang)
        if not src_code or not tgt_code:
            supported = ", ".join(sorted(LANGUAGE_CODE_MAP.keys()))
            raise ValueError(
                f"Idioma no soportado por este motor ('{source_lang}' -> '{target_lang}'). "
                f"Soportados actualmente: {supported}"
            )

        import torch

        self._tokenizer.src_lang = src_code
        forced_bos_token_id = self._tokenizer.convert_tokens_to_ids(tgt_code)

        results: list[str] = []
        total = len(texts)

        for i, text in enumerate(texts):
            if not text.strip():
                results.append("")
            else:
                inputs = self._tokenizer(text, return_tensors="pt").to(self._device)
                with torch.no_grad():
                    generated = self._model.generate(
                        **inputs,
                        forced_bos_token_id=forced_bos_token_id,
                        max_length=512,
                    )
                translated = self._tokenizer.batch_decode(generated, skip_special_tokens=True)[0]
                results.append(translated)

            if on_progress:
                pct = min(99, int((i + 1) / total * 100)) if total else 100
                on_progress(pct, f"Traduciendo línea {i + 1}/{total}...")

        if on_progress:
            on_progress(100, "Traducción completa.")

        return results
