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


# ---------------------------------------------------------------------
# Exportación de video con subtítulos incrustados (Fase 11 del plan)
# ---------------------------------------------------------------------

# Codecs de hardware conocidos, por plataforma: NVENC (NVIDIA, todas),
# QSV (Intel, todas), AMF (AMD, solo Windows). Se listan todos aquí y se
# filtran según lo que el build de FFmpeg del usuario realmente soporte
# (ver `get_available_encoders`) — así en Linux/macOS sin AMF no se
# ofrece esa opción, y en Windows con GPU dedicada sí aparecen NVENC/QSV.
KNOWN_ENCODERS: dict[str, dict] = {
    "libx264":    {"label": "H.264 (CPU)",                "hardware": False},
    "libx265":    {"label": "H.265 / HEVC (CPU)",          "hardware": False},
    "h264_nvenc": {"label": "H.264 (NVIDIA NVENC)",        "hardware": True},
    "hevc_nvenc": {"label": "H.265 / HEVC (NVIDIA NVENC)", "hardware": True},
    "h264_qsv":   {"label": "H.264 (Intel Quick Sync)",    "hardware": True},
    "hevc_qsv":   {"label": "H.265 / HEVC (Intel Quick Sync)", "hardware": True},
    "h264_amf":   {"label": "H.264 (AMD AMF)",             "hardware": True},
    "hevc_amf":   {"label": "H.265 / HEVC (AMD AMF)",      "hardware": True},
}


def get_available_encoders() -> list[dict]:
    """
    Lista los encoders de `KNOWN_ENCODERS` que el binario de FFmpeg
    instalado realmente trae compilados. Nota: esto NO confirma que el
    hardware correspondiente esté presente (un FFmpeg puede traer
    'h264_nvenc' compilado sin que haya una GPU NVIDIA real) — es una
    limitación inherente a la detección estática. Si un encoder de
    hardware falla al usarse de verdad, `burn_subtitles` da un mensaje
    de error claro sugiriendo volver a 'libx264 (CPU)'.
    """
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        return []

    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return []

    output = result.stdout
    return [
        {"id": name, "label": info["label"], "hardware": info["hardware"]}
        for name, info in KNOWN_ENCODERS.items()
        if name in output
    ]


def _quality_args(encoder: str, quality: str) -> list[str]:
    q = quality if quality in ("low", "medium", "high") else "medium"

    if encoder == "libx264":
        preset = {"low": "veryfast", "medium": "medium", "high": "slow"}[q]
        crf = {"low": "28", "medium": "23", "high": "18"}[q]
        return ["-preset", preset, "-crf", crf]

    if encoder == "libx265":
        preset = {"low": "veryfast", "medium": "medium", "high": "slow"}[q]
        crf = {"low": "30", "medium": "26", "high": "20"}[q]
        return ["-preset", preset, "-crf", crf]

    if encoder in ("h264_nvenc", "hevc_nvenc"):
        cq = {"low": "32", "medium": "25", "high": "19"}[q]
        return ["-preset", "p4", "-rc", "vbr", "-cq", cq]

    if encoder in ("h264_qsv", "hevc_qsv"):
        gq = {"low": "32", "medium": "25", "high": "19"}[q]
        return ["-global_quality", gq]

    if encoder in ("h264_amf", "hevc_amf"):
        amf_quality = {"low": "speed", "medium": "balanced", "high": "quality"}[q]
        return ["-quality", amf_quality]

    return ["-crf", "23"]  # fallback genérico, no debería llegar aquí


def _escape_subtitles_filter_path(path: str) -> str:
    """
    El filtro `subtitles=` de FFmpeg tiene su propia sintaxis de escape,
    notoriamente delicada en Windows por los dos puntos de 'C:\\...'.
    La receta que funciona de forma consistente: usar barras normales en
    vez de invertidas, y escapar los dos puntos con backslash.
    """
    posix_path = path.replace("\\", "/")
    return posix_path.replace(":", "\\:")


def burn_subtitles(
    video_path: str,
    subtitle_path: str,
    output_path: str,
    encoder: str = "libx264",
    quality: str = "medium",
    resolution: str | None = None,
    duration_hint: float | None = None,
    on_progress: ProgressCallback | None = None,
) -> None:
    """
    Incrusta (quema) subtítulos directamente en el video de salida,
    re-codificando con el encoder/calidad/resolución elegidos. A
    diferencia de la extracción de audio o de frames, esto SÍ requiere
    decodificar y re-codificar el video completo — es la operación más
    pesada de todo el pipeline, y puede tardar bastante en videos largos
    o con encoders de CPU en modo alta calidad.
    """
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    escaped_sub_path = _escape_subtitles_filter_path(subtitle_path)
    vf_parts = [f"subtitles=filename='{escaped_sub_path}'"]
    if resolution:
        width, height = resolution.split("x")
        vf_parts.append(f"scale={width}:{height}")
    vf = ",".join(vf_parts)

    cmd = [
        ffmpeg, "-y",
        "-i", video_path,
        "-vf", vf,
        "-c:v", encoder,
        *_quality_args(encoder, quality),
        "-c:a", "aac", "-b:a", "192k",
        "-progress", "pipe:1", "-nostats",
        output_path,
    ]

    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    assert process.stdout is not None

    try:
        for raw_line in process.stdout:
            line = raw_line.strip()
            if line.startswith("out_time=") and duration_hint:
                seconds = _parse_ffmpeg_timestamp(line.split("=", 1)[1])
                if seconds is not None and on_progress:
                    pct = min(99.0, (seconds / duration_hint) * 100) if duration_hint > 0 else 0.0
                    on_progress(pct, f"Exportando video... {int(seconds)}s / {int(duration_hint)}s")
            elif line == "progress=end":
                break
    finally:
        process.wait()

    if process.returncode != 0:
        hint = ""
        if encoder != "libx264":
            hint = " Si el problema persiste, probá con 'H.264 (CPU)', que siempre funciona sin depender de hardware específico."
        raise RuntimeError(f"FFmpeg falló exportando el video (código {process.returncode}).{hint}")

    if on_progress:
        on_progress(100, "Exportación completa.")

    logger.info(f"Video exportado con subtítulos incrustados: {output_path} (encoder={encoder}, calidad={quality})")


def split_audio_into_chunks(audio_path: str, output_dir: str, chunk_minutes: float = 10.0) -> list[dict]:
    """
    Divide un WAV largo en fragmentos de `chunk_minutes` minutos usando
    el demuxer `-f segment` de FFmpeg — una sola pasada de lectura, sin
    re-codificar (`-c copy`), así que es prácticamente instantáneo sin
    importar cuánto dure el archivo.

    Fase 14 del plan ("Rendimiento"): en vez de pasarle a Faster-Whisper
    una película entera de una sola vez, se transcribe bloque por bloque
    de 5 a 15 minutos, lo cual acota el pico de memoria usado por el
    modelo y permite persistir resultados de forma incremental (el
    usuario puede empezar a revisar el principio de la transcripción
    mientras el resto todavía se está procesando).

    Devuelve una lista ordenada de `{"path": ruta_del_bloque, "start_offset": segundos}`.
    """
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    pattern = str(output_path / "chunk_%04d.wav")
    segment_seconds = max(1, int(chunk_minutes * 60))

    cmd = [
        ffmpeg, "-y",
        "-i", audio_path,
        "-f", "segment",
        "-segment_time", str(segment_seconds),
        "-c", "copy",
        pattern,
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"FFmpeg tardó demasiado dividiendo el audio en bloques: {audio_path}") from exc

    if result.returncode != 0:
        raise RuntimeError(f"No se pudo dividir el audio en bloques: {result.stderr.strip()}")

    chunk_paths = sorted(output_path.glob("chunk_*.wav"))
    return [
        {"path": str(chunk_path), "start_offset": i * segment_seconds}
        for i, chunk_path in enumerate(chunk_paths)
    ]


def extract_frames(video_path: str, output_dir: str, interval_seconds: float = 3.0, max_width: int = 960) -> list[str]:
    """
    Extrae un frame cada `interval_seconds` usando el filtro `fps` de
    FFmpeg — un solo proceso decodifica el video UNA vez y va escribiendo
    frames a intervalos regulares, en vez de hacer un seek por frame
    (mucho más lento). Usado por el pipeline de OCR (Fase 8).

    Los frames se redimensionan a `max_width` para acelerar la inferencia
    de OCR después; no hace falta resolución completa para detectar texto.
    """
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError(FFMPEG_INSTALL_HINT)

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    pattern = str(output_path / "frame_%06d.jpg")

    fps_value = 1.0 / interval_seconds if interval_seconds > 0 else 1.0
    cmd = [
        ffmpeg, "-y",
        "-i", video_path,
        "-vf", f"fps={fps_value},scale={max_width}:-2",
        "-qscale:v", "3",
        pattern,
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"FFmpeg tardó demasiado extrayendo frames de: {video_path}") from exc

    if result.returncode != 0:
        raise RuntimeError(f"No se pudieron extraer frames: {result.stderr.strip()}")

    frames = sorted(output_path.glob("frame_*.jpg"))
    return [str(f) for f in frames]
