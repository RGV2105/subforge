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

    video: Mapped["Video"] = relationship(back_populates="segments")


class HistoryEntry(Base):
    """Registro persistente de cambios importantes del proyecto (mas alla
    del undo/redo de la sesion actual), para poder ver "qué se cambió y
    cuándo" en proyectos que abarcan varias sesiones (plan v2, seccion 7)."""
    __tablename__ = "history_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    action: Mapped[str] = mapped_column(String(100))  # ej: "transcription_run", "segment_edited"
    description: Mapped[str] = mapped_column(Text, default="")
