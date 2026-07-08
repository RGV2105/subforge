"""
Modelos de datos que viven DENTRO de cada proyecto (`data.db`, ver plan
v2 seccion 7 "Sistema de proyectos"). Cada proyecto tiene su propia base
SQLite, aislada de las demas, para que sea autocontenido y facil de
respaldar/mover como carpeta.

Tablas:
  - segments: una fila por segmento de transcripcion/traduccion (unidad
    minima que usa el Cache Manager, ver plan v2 seccion 5).
  - history_entries: registro persistente de cambios (mas alla del
    undo/redo en memoria de la sesion actual).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Video(Base):
    """Un video importado dentro del proyecto (un proyecto puede tener
    varios, pensando ya en el procesamiento por lotes de la Fase 12)."""
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(500))
    original_path: Mapped[str] = mapped_column(String(1000))
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(50), nullable=True)
    codec: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detected_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    audio_extracted_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    audio_sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audio_channels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    translation_target_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)

    segments: Mapped[list["Segment"]] = relationship(back_populates="video", cascade="all, delete-orphan")


class Segment(Base):
    """Unidad minima de trabajo: una linea de transcripcion, con su
    traduccion asociada si existe. Es tambien la unidad del Cache
    Manager (plan v2, seccion 5): cada segmento se puede marcar `dirty`
    de forma independiente."""
    __tablename__ = "segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"))
    order_index: Mapped[int] = mapped_column(Integer)  # posicion en la linea de tiempo

    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)

    text_original: Mapped[str] = mapped_column(Text, default="")
    text_translated: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata de procedencia, usada por el Cache Manager para saber si
    # hay que recalcular algo cuando cambian modelo/parametros.
    source_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    speech_engine_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    translation_engine_used: Mapped[str | None] = mapped_column(String(100), nullable=True)

    is_manually_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    translation_dirty: Mapped[bool] = mapped_column(Boolean, default=True)

    # Timestamps por palabra (JSON: [{"word":..,"start":..,"end":..}, ...]),
    # provistos por Faster-Whisper (Fase 5) y usados por el generador de
    # subtítulos (Fase 9) para elegir puntos de corte en pausas/puntuación
    # reales en vez de dividir el texto a ciegas. Se invalida (None) si el
    # usuario edita el texto a mano o lo divide manualmente, ya que en ese
    # caso el timing por palabra original ya no es confiable.
    words_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    video: Mapped["Video"] = relationship(back_populates="segments")


class OcrDetection(Base):
    """
    Texto detectado en pantalla (carteles, subtítulos incrustados, texto
    de manga/anime, etc. — plan v2, sección "1. Agregar OCR"), analogía
    de `Segment` pero para lo que se ve en el video en vez de lo que se
    escucha. Cada detección ya viene consolidada a lo largo del tiempo
    que el texto permanece en pantalla (ver `ocr_service._consolidate_detections`),
    no una fila por frame analizado.
    """
    __tablename__ = "ocr_detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"))
    order_index: Mapped[int] = mapped_column(Integer)

    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)

    text: Mapped[str] = mapped_column(Text, default="")
    text_translated: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Nombre de archivo (no ruta completa) de la miniatura del frame
    # donde se detectó por primera vez, dentro de
    # media/ocr_frames/{video_id}/ del proyecto.
    frame_filename: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # El usuario decide si esta detección termina incluida en los
    # subtítulos finales o no (plan v1: "el usuario decide: Solo voz /
    # Solo texto / Ambos", a nivel de cada detección individual).
    included: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


class BatchQueue(Base):
    """
    Cola de procesamiento por lotes (Fase 12 del plan): aplica la misma
    serie de pasos (extraer audio, transcribir, traducir, exportar...) a
    varios videos del proyecto en secuencia, de forma automática. Se
    persiste en la base de datos del proyecto para sobrevivir a cerrar y
    reabrir la aplicación.
    """
    __tablename__ = "batch_queues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    steps_json: Mapped[str] = mapped_column(Text)  # ej: ["extract_audio","transcribe","translate"]
    config_json: Mapped[str] = mapped_column(Text)  # parámetros: model_size, target_language, encoder, etc.
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


class BatchQueueItem(Base):
    """Un video dentro de una cola, con su propio estado de avance."""
    __tablename__ = "batch_queue_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    queue_id: Mapped[int] = mapped_column(ForeignKey("batch_queues.id"))
    video_id: Mapped[int] = mapped_column(Integer)
    order_index: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    current_step: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class HistoryEntry(Base):
    """Registro persistente de cambios importantes del proyecto (mas alla
    del undo/redo de la sesion actual), para poder ver "qué se cambió y
    cuándo" en proyectos que abarcan varias sesiones (plan v2, seccion 7)."""
    __tablename__ = "history_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    action: Mapped[str] = mapped_column(String(100))  # ej: "transcription_run", "segment_edited"
    description: Mapped[str] = mapped_column(Text, default="")
