"""
Cada proyecto tiene su propio archivo `data.db` (SQLite), no hay una
base de datos global compartida entre proyectos. Este módulo crea/abre
el engine correspondiente a la carpeta de un proyecto concreto.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import logger
from app.db.models import Base

# Columnas agregadas a tablas EXISTENTES despues de su version inicial.
# Como todavia no usamos una herramienta de migraciones real (Alembic
# llegaria en una fase mas adelante), aplicamos un "ALTER TABLE ADD
# COLUMN" ad-hoc por tabla — asi un proyecto creado en una fase anterior
# (como "corto") sigue abriendo sin errores tras agregar campos nuevos
# en fases posteriores. Tablas creadas desde cero (ej. ocr_detections en
# la Fase 8) no necesitan entrada aqui: `create_all` ya las crea completas.
_COLUMNS_ADDED_LATER: dict[str, dict[str, str]] = {
    "videos": {
        "audio_sample_rate": "INTEGER",
        "audio_channels": "INTEGER",
        "translation_target_language": "VARCHAR(20)",
    },
    "segments": {
        "words_json": "TEXT",
    },
}


def _migrate_legacy_schema(engine) -> None:
    with engine.connect() as conn:
        for table_name, columns in _COLUMNS_ADDED_LATER.items():
            existing_tables = [
                row[0] for row in conn.exec_driver_sql(
                    f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table_name}'"
                ).fetchall()
            ]
            if not existing_tables:
                continue  # tabla recien creada por create_all, ya tiene todas las columnas

            existing_columns = {
                row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()
            }
            for column_name, column_type in columns.items():
                if column_name not in existing_columns:
                    conn.exec_driver_sql(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                    logger.info(f"Migración: columna '{column_name}' agregada a la tabla {table_name}.")
        conn.commit()


def get_project_engine(project_dir: Path):
    db_path = project_dir / "data.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    _migrate_legacy_schema(engine)
    return engine


def get_project_session(project_dir: Path) -> Session:
    engine = get_project_engine(project_dir)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()
