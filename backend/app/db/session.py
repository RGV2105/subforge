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

# Columnas agregadas al modelo Video despues de la version inicial.
# Como todavia no usamos una herramienta de migraciones real (Alembic
# llegaria en una fase mas adelante), aplicamos un "ALTER TABLE ADD
# COLUMN" ad-hoc para las bases de datos de proyectos creados con un
# esquema anterior — asi un proyecto creado en la Fase 2/3 (como
# "corto") sigue abriendo sin errores tras agregar campos en la Fase 4.
_VIDEO_COLUMNS_ADDED_LATER = {
    "audio_sample_rate": "INTEGER",
    "audio_channels": "INTEGER",
    "translation_target_language": "VARCHAR(20)",
}


def _migrate_legacy_schema(engine) -> None:
    with engine.connect() as conn:
        existing_tables = [
            row[0] for row in conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='videos'"
            ).fetchall()
        ]
        if not existing_tables:
            return  # tabla recien creada por create_all, ya tiene todas las columnas

        existing_columns = {
            row[1] for row in conn.exec_driver_sql("PRAGMA table_info(videos)").fetchall()
        }
        for column_name, column_type in _VIDEO_COLUMNS_ADDED_LATER.items():
            if column_name not in existing_columns:
                conn.exec_driver_sql(f"ALTER TABLE videos ADD COLUMN {column_name} {column_type}")
                logger.info(f"Migración: columna '{column_name}' agregada a la tabla videos.")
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
