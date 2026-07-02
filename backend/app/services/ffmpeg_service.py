"""
Wrapper de FFmpeg/FFprobe.

En desarrollo se espera que el usuario tenga FFmpeg instalado y en el
PATH del sistema. En producción (Fase 9, empaquetado) se distribuirá un
binario estático embebido en `resources/`, y este módulo se actualizará
para preferirlo sobre el del PATH.

Todas las operaciones aquí son deliberadamente rápidas y NO decodifican
el video completo (ffprobe solo lee metadata/headers, la miniatura solo
busca un frame puntual) — coherente con la filosofía de "nunca cargar
el video completo en memoria" del plan, incluso en esta fase temprana.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from app.core.logging import logger

ProgressCallback = Callable[[float, str], None]

FFMPEG_INSTALL_HINT = (
    "FFmpeg no está instalado o no se encuentra en el PATH del sistema. "
    "En Windows: instala con 'winget install ffmpeg' desde una terminal, "
    "o descarga un build estático desde https://www.gyan.dev/ffmpeg/builds/ "
    "y agrega su carpeta 'bin' al PATH. Reinicia la terminal después de instalar."
)


def get_ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def get_ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def is_available() -> bool:
    return get_ffmpeg_path() is not None and get_ffprobe_path() is not None


def probe_video(path: str) -> dict:
    """Lee metadata de un video (duración, fps, resolución, códec, audio)
    sin decodificar sus frames — es una operación casi instantánea sin
    importar la duración del archivo."""
    ffprobe = get_ffprobe_path()
    if not ffprobe:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    cmd = [
        ffprobe, "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffprobe tardó demasiado analizando el archivo: {path}") from exc

    if result.returncode != 0:
        raise RuntimeError(f"ffprobe no pudo leer el archivo (¿formato no soportado o corrupto?): {result.stderr.strip()}")

    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})

    duration = float(fmt["duration"]) if fmt.get("duration") else None

    fps = None
    if video_stream and video_stream.get("r_frame_rate"):
        num_str, _, den_str = video_stream["r_frame_rate"].partition("/")
        try:
            num, den = float(num_str), float(den_str or 1)
            fps = round(num / den, 2) if den else None
        except ValueError:
            fps = None

    resolution = None
    if video_stream and video_stream.get("width") and video_stream.get("height"):
        resolution = f"{video_stream['width']}x{video_stream['height']}"

    return {
        "duration_seconds": duration,
        "fps": fps,
        "resolution": resolution,
        "codec": video_stream.get("codec_name") if video_stream else None,
        "has_audio": audio_stream is not None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") else None,
    }


def extract_thumbnail(path: str, output_path: str, at_seconds: float = 1.0) -> None:
    """Extrae un único frame como miniatura JPG, redimensionado a 320px
    de ancho. Busca directamente el timestamp pedido sin decodificar los
    frames anteriores (`-ss` antes de `-i` hace un seek rápido)."""
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg, "-y",
        "-ss", str(max(0.0, at_seconds)),
        "-i", path,
        "-frames:v", "1",
        "-vf", "scale=320:-2",
        output_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffmpeg tardó demasiado generando la miniatura de: {path}") from exc

    if result.returncode != 0 or not Path(output_path).exists():
        raise RuntimeError(f"No se pudo generar la miniatura: {result.stderr.strip()}")

    logger.debug(f"Miniatura generada: {output_path}")


def extract_audio(
    input_path: str,
    output_path: str,
    sample_rate: int = 16000,
    channels: int = 1,
    duration_hint: float | None = None,
    on_progress: ProgressCallback | None = None,
) -> None:
    """
    Extrae el audio de un video a un WAV (PCM 16-bit), configurable en
    canales y frecuencia de muestreo (plan v1, sección "3. Extracción
    del audio"). Procesa por streaming — FFmpeg nunca carga el video
    completo en memoria, lo cual importa especialmente para películas
    de 2+ horas (plan v1, sección 14 "Rendimiento").

    Si se conoce `duration_hint` (la duración total del video, ya
    disponible por probe_video), se reporta progreso real 0-100% leyendo
    la salida de `-progress pipe:1` de FFmpeg. Sin esa referencia, se
    reportan solo mensajes de estado sin porcentaje preciso.
    """
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg, "-y",
        "-i", input_path,
        "-vn",                     # descarta el video, solo interesa el audio
        "-ac", str(channels),
        "-ar", str(sample_rate),
        "-c:a", "pcm_s16le",
        "-progress", "pipe:1",
        "-nostats",
        output_path,
    ]

    process = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )
    assert process.stdout is not None

    try:
        for raw_line in process.stdout:
            line = raw_line.strip()
            if line.startswith("out_time=") and duration_hint:
                time_str = line.split("=", 1)[1]
                seconds = _parse_ffmpeg_timestamp(time_str)
                if seconds is not None and on_progress:
                    pct = min(99.0, (seconds / duration_hint) * 100) if duration_hint > 0 else 0.0
                    on_progress(pct, f"Extrayendo audio... {int(seconds)}s / {int(duration_hint)}s")
            elif line == "progress=end":
                break
    finally:
        process.wait()

    if process.returncode != 0:
        raise RuntimeError(f"FFmpeg falló extrayendo el audio (código {process.returncode}).")

    if on_progress:
        on_progress(100, "Audio extraído.")
    logger.info(f"Audio extraído: {output_path} ({sample_rate}Hz, {channels}ch)")


def _parse_ffmpeg_timestamp(time_str: str) -> float | None:
    """Convierte 'HH:MM:SS.microseconds' (formato de -progress) a segundos."""
    try:
        h, m, s = time_str.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except (ValueError, AttributeError):
        return None
