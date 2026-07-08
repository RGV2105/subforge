"""
Generador de subtítulos (Fase 9 del plan).

Combina:
  - Segmentos de voz (transcripción y, si existe, su traducción).
  - Detecciones OCR incluidas (`included=True`).
en una única línea de tiempo de "cues" de subtítulos, aplicando reglas
configurables (líneas máximas, caracteres por línea, duración
mínima/máxima, velocidad de lectura) y usando los timestamps por
palabra de Faster-Whisper (Fase 5, columna `Segment.words_json`) para
elegir puntos de corte en pausas y puntuación reales, en vez de dividir
el texto a ciegas por cantidad de caracteres.

No usa ningún modelo de IA para esto — con timestamps por palabra +
puntuación + reglas de CPL/CPS alcanza para una división con buena
calidad y se mantiene rápido y 100% offline (plan v2, sección 4).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pysubs2

from app.core.logging import logger
from app.db.models import OcrDetection, Segment
from app.db.session import get_project_session
from app.services.project_service import get_project_dir

SUPPORTED_FORMATS = ["srt", "ass", "ssa", "vtt", "txt", "lrc"]
PUNCT_BREAK_CHARS = ".,;:!?…"


@dataclass
class SubtitleRules:
    max_chars_per_line: int = 42
    max_lines: int = 2
    max_chars_per_second: float = 17.0
    min_duration: float = 1.0
    max_duration: float = 7.0
    gap_threshold: float = 0.3  # segundos entre palabras considerados "pausa"


@dataclass
class SubtitleCue:
    start: float
    end: float
    text: str  # puede contener "\n" si son varias líneas


def _word_wrap(text: str, max_chars_per_line: int, max_lines: int) -> list[str]:
    """Envuelve texto en como máximo `max_lines` líneas de hasta
    `max_chars_per_line` caracteres, sin cortar palabras a la mitad."""
    words = text.split()
    if not words:
        return [text]

    lines: list[str] = []
    current = ""

    for idx, word in enumerate(words):
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars_per_line:
            current = candidate
            continue

        if current:
            lines.append(current)
        current = word

        if len(lines) >= max_lines - 1:
            current = " ".join(words[idx:])
            break

    if current:
        lines.append(current)

    return lines[:max_lines] if lines else [text]


def _load_words(words_json: str | None) -> list[dict] | None:
    if not words_json:
        return None
    try:
        words = json.loads(words_json)
        return words if words else None
    except (ValueError, TypeError):
        return None


def _find_best_split_index(words: list[dict], target_time: float, gap_threshold: float) -> int:
    """Busca dónde cortar en dos: preferentemente en una pausa real y/o
    tras puntuación, cerca del tiempo objetivo (división proporcional)."""
    best_idx = None
    best_score = None

    for i in range(len(words) - 1):
        word_end = words[i]["end"]
        next_start = words[i + 1]["start"]
        gap = next_start - word_end
        distance = abs(word_end - target_time)
        ends_with_punct = words[i]["word"].strip()[-1:] in PUNCT_BREAK_CHARS

        score = distance - (2.0 if gap >= gap_threshold else 0.0) - (1.0 if ends_with_punct else 0.0)

        if best_score is None or score < best_score:
            best_score = score
            best_idx = i

    return best_idx if best_idx is not None else max(0, len(words) // 2 - 1)


def _split_long_text(
    text: str, start: float, end: float, words: list[dict] | None, rules: SubtitleRules
) -> list[SubtitleCue]:
    """Divide un bloque de texto largo (que excede duración/CPS máximos)
    en varios cues, usando pausas reales si hay timestamps por palabra,
    o división proporcional por caracteres si no los hay."""
    duration = end - start
    n_parts = max(2, int(duration // rules.max_duration) + 1)

    if words:
        cues: list[SubtitleCue] = []
        remaining_words = words
        remaining_start = start

        for part in range(n_parts - 1):
            remaining_duration = end - remaining_start
            parts_left = n_parts - part
            target_time = remaining_start + remaining_duration / parts_left

            split_idx = _find_best_split_index(remaining_words, target_time, rules.gap_threshold)
            left_words = remaining_words[: split_idx + 1]
            right_words = remaining_words[split_idx + 1:]
            if not left_words or not right_words:
                break

            left_text = " ".join(w["word"] for w in left_words).strip()
            left_end = left_words[-1]["end"]
            lines = _word_wrap(left_text, rules.max_chars_per_line, rules.max_lines)
            cues.append(SubtitleCue(start=remaining_start, end=left_end, text="\n".join(lines)))

            remaining_words = right_words
            remaining_start = right_words[0]["start"]

        if remaining_words:
            right_text = " ".join(w["word"] for w in remaining_words).strip()
            lines = _word_wrap(right_text, rules.max_chars_per_line, rules.max_lines)
            cues.append(SubtitleCue(start=remaining_start, end=end, text="\n".join(lines)))

        return cues

    words_text = text.split()
    if not words_text:
        return [SubtitleCue(start=start, end=end, text=text)]

    chunk_size = max(1, len(words_text) // n_parts)
    chunks = [words_text[i:i + chunk_size] for i in range(0, len(words_text), chunk_size)]

    char_total = len(text) or 1
    cues = []
    t = start
    for chunk in chunks:
        chunk_text = " ".join(chunk)
        fraction = len(chunk_text) / char_total
        chunk_duration = duration * fraction
        lines = _word_wrap(chunk_text, rules.max_chars_per_line, rules.max_lines)
        cues.append(SubtitleCue(start=t, end=min(end, t + chunk_duration), text="\n".join(lines)))
        t += chunk_duration

    return cues


def _segment_to_cues(text: str, start: float, end: float, words_json: str | None, rules: SubtitleRules) -> list[SubtitleCue]:
    text = text.strip()
    duration = end - start
    if not text or duration <= 0:
        return []

    implied_cps = len(text) / duration
    needs_split = duration > rules.max_duration or implied_cps > rules.max_chars_per_second

    if not needs_split:
        lines = _word_wrap(text, rules.max_chars_per_line, rules.max_lines)
        return [SubtitleCue(start=start, end=end, text="\n".join(lines))]

    words = _load_words(words_json)
    return _split_long_text(text, start, end, words, rules)


def build_cues(
    project_id: str,
    video_id: int,
    source: str = "original",
    rules: SubtitleRules | None = None,
    include_ocr: bool = False,
) -> list[SubtitleCue]:
    """`source`: "original" (texto transcrito) o "translated" (usa la
    traducción cuando existe; si un segmento puntual no está traducido,
    cae a su texto original para no dejar huecos)."""
    rules = rules or SubtitleRules()
    project_dir = get_project_dir(project_id)
    session = get_project_session(project_dir)
    try:
        segments = (
            session.query(Segment)
            .filter(Segment.video_id == video_id)
            .order_by(Segment.order_index)
            .all()
        )

        cues: list[SubtitleCue] = []
        for seg in segments:
            if source == "translated":
                text = seg.text_translated or seg.text_original
                words_json = None
            else:
                text = seg.text_original
                words_json = seg.words_json

            cues.extend(_segment_to_cues(text, seg.start_time, seg.end_time, words_json, rules))

        if include_ocr:
            detections = (
                session.query(OcrDetection)
                .filter(OcrDetection.video_id == video_id, OcrDetection.included.is_(True))
                .order_by(OcrDetection.order_index)
                .all()
            )
            for det in detections:
                text = det.text_translated if (source == "translated" and det.text_translated) else det.text
                cues.extend(_segment_to_cues(text, det.start_time, det.end_time, None, rules))

        cues.sort(key=lambda c: c.start)

        for i, cue in enumerate(cues):
            if cue.end - cue.start < rules.min_duration:
                cue.end = cue.start + rules.min_duration
            if i > 0 and cue.start < cues[i - 1].end:
                cues[i - 1].end = cue.start

        return cues
    finally:
        session.close()


def export_subtitles(
    project_id: str,
    video_id: int,
    format: str,
    source: str = "original",
    rules: SubtitleRules | None = None,
    include_ocr: bool = False,
) -> Path:
    if format not in SUPPORTED_FORMATS:
        raise ValueError(f"Formato no soportado: '{format}'. Soportados: {', '.join(SUPPORTED_FORMATS)}")

    cues = build_cues(project_id, video_id, source=source, rules=rules, include_ocr=include_ocr)
    if not cues:
        raise RuntimeError(
            "No hay contenido para generar subtítulos. "
            "¿El video ya está transcrito (y traducido, si pediste esa fuente)?"
        )

    project_dir = get_project_dir(project_id)
    subtitles_dir = project_dir / "subtitles"
    subtitles_dir.mkdir(exist_ok=True)

    suffix = "traducido" if source == "translated" else "original"
    output_path = subtitles_dir / f"video_{video_id}_{suffix}.{format}"

    if format == "txt":
        lines = [cue.text.replace("\n", " ") for cue in cues]
        output_path.write_text("\n".join(lines), encoding="utf-8")
    elif format == "lrc":
        _write_lrc(cues, output_path)
    else:
        subs = pysubs2.SSAFile()
        for cue in cues:
            subs.append(pysubs2.SSAEvent(
                start=pysubs2.make_time(s=cue.start),
                end=pysubs2.make_time(s=cue.end),
                text=cue.text.replace("\n", "\\N"),
            ))
        subs.save(str(output_path), format_=format)

    logger.info(f"Subtítulos exportados: {output_path} ({len(cues)} cues, formato={format})")
    return output_path


def _write_lrc(cues: list[SubtitleCue], output_path: Path) -> None:
    """LRC (letras de canciones) usa timestamps simples '[mm:ss.xx]' por
    línea — pysubs2 no lo soporta nativamente, se genera a mano."""
    lines = []
    for cue in cues:
        minutes = int(cue.start // 60)
        seconds = cue.start % 60
        timestamp = f"[{minutes:02d}:{seconds:05.2f}]"
        lines.append(f"{timestamp}{cue.text.replace(chr(10), ' ')}")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def preview_cues(
    project_id: str,
    video_id: int,
    source: str = "original",
    rules: SubtitleRules | None = None,
    include_ocr: bool = False,
) -> dict:
    """Devuelve los cues calculados sin escribir ningún archivo — para
    que el frontend muestre una vista previa en vivo mientras el usuario
    ajusta las reglas (CPL, duración, etc.) antes de exportar."""
    cues = build_cues(project_id, video_id, source, rules, include_ocr)
    return {
        "cue_count": len(cues),
        "cues": [{"start": c.start, "end": c.end, "text": c.text} for c in cues],
    }


def get_subtitle_path(project_id: str, filename: str) -> Path:
    project_dir = get_project_dir(project_id)
    path = project_dir / "subtitles" / filename
    if not path.exists():
        raise FileNotFoundError(f"Archivo de subtítulos no encontrado: {filename}")
    return path
