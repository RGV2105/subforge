"""
Servicio de proyectos (Fase 2 del plan).

Cada proyecto es una CARPETA autocontenida bajo `settings.projects_dir`:

    mi_proyecto/
    ├── manifest.json      # metadata general
    ├── media/              # video original (o referencia) + audio extraido
    ├── data.db             # SQLite: segments, historial (ver db/models.py)
    ├── subtitles/           # .srt/.ass generados
    ├── config.json          # motores usados, parametros, estilo visual
    └── backups/
        ├── backup_2026-06-28_1900.zip
        └── ...

Este modulo es la unica parte del backend que sabe leer/escribir esta
estructura; el resto de servicios reciben un `project_dir` (Path) y
trabajan dentro de el.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import logger

MANIFEST_FILENAME = "manifest.json"
CONFIG_FILENAME = "config.json"
APP_VERSION = "0.1.0"  # se usa para saber con que version de SubForge se creo un proyecto

# Cuantos backups automaticos se conservan como maximo (rotacion, plan v2 seccion 7).
MAX_BACKUPS = 10


@dataclass
class ProjectManifest:
    project_id: str
    name: str
    app_version: str
    created_at: str
    updated_at: str
    source_language: str | None = None
    target_languages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "ProjectManifest":
        return ProjectManifest(**data)


def _slugify(name: str) -> str:
    """Convierte un nombre de proyecto en un slug seguro para carpeta,
    p. ej. 'Mi Película 2026!' -> 'mi-pelicula-2026'."""
    import unicodedata

    normalized = unicodedata.normalize("NFKD", name.strip().lower())
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    return slug or "proyecto"


def _unique_project_dir(base_name: str) -> Path:
    settings = get_settings()
    slug = _slugify(base_name)
    candidate = settings.projects_dir / slug
    counter = 1
    while candidate.exists():
        counter += 1
        candidate = settings.projects_dir / f"{slug}-{counter}"
    return candidate


def create_project(name: str) -> ProjectManifest:
    """Crea la estructura completa de un proyecto nuevo en disco."""
    project_dir = _unique_project_dir(name)
    for sub in ("media", "subtitles", "backups", "history"):
        (project_dir / sub).mkdir(parents=True, exist_ok=True)

    now = dt.datetime.utcnow().isoformat()
    manifest = ProjectManifest(
        project_id=project_dir.name,
        name=name,
        app_version=APP_VERSION,
        created_at=now,
        updated_at=now,
    )
    _write_manifest(project_dir, manifest)
    _write_default_config(project_dir)

    # Inicializa la base SQLite del proyecto (tablas vacías).
    from app.db.session import get_project_engine
    get_project_engine(project_dir)

    logger.info(f"Proyecto creado: '{name}' en {project_dir}")
    return manifest


def _write_manifest(project_dir: Path, manifest: ProjectManifest) -> None:
    (project_dir / MANIFEST_FILENAME).write_text(
        json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _write_default_config(project_dir: Path) -> None:
    default_config = {
        "speech_engine": "faster-whisper",
        "speech_model_size": "small",
        "translation_engine": None,
        "ocr_enabled": False,
        "subtitle_style": {
            "font": "Arial",
            "size": 24,
            "color": "#FFFFFF",
            "outline_color": "#000000",
            "position": "bottom-center",
        },
    }
    (project_dir / CONFIG_FILENAME).write_text(
        json.dumps(default_config, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def get_project_dir(project_id: str) -> Path:
    settings = get_settings()
    project_dir = settings.projects_dir / project_id
    if not project_dir.exists():
        raise FileNotFoundError(f"Proyecto no encontrado: {project_id}")
    return project_dir


def open_project(project_id: str) -> ProjectManifest:
    project_dir = get_project_dir(project_id)
    manifest_path = project_dir / MANIFEST_FILENAME
    if not manifest_path.exists():
        raise FileNotFoundError(f"El proyecto '{project_id}' no tiene manifest.json — carpeta corrupta o no es un proyecto SubForge.")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return ProjectManifest.from_dict(data)


def list_projects() -> list[ProjectManifest]:
    settings = get_settings()
    if not settings.projects_dir.exists():
        return []

    projects: list[ProjectManifest] = []
    for entry in settings.projects_dir.iterdir():
        if not entry.is_dir():
            continue
        manifest_path = entry / MANIFEST_FILENAME
        if manifest_path.exists():
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                projects.append(ProjectManifest.from_dict(data))
            except Exception:  # noqa: BLE001
                logger.warning(f"No se pudo leer manifest de {entry}, se omite.")
    # Mas recientemente actualizados primero.
    projects.sort(key=lambda p: p.updated_at, reverse=True)
    return projects


def touch_project(project_id: str) -> None:
    """Actualiza `updated_at` del manifest — se llama tras cualquier
    edicion relevante para que 'Historial' en Home ordene por uso reciente."""
    project_dir = get_project_dir(project_id)
    manifest = open_project(project_id)
    manifest.updated_at = dt.datetime.utcnow().isoformat()
    _write_manifest(project_dir, manifest)


def add_target_language(project_id: str, language: str) -> None:
    """Registra un idioma de traducción usado en el proyecto (Fase 7).
    El manifest ya traía `target_languages: list[str]` desde la Fase 2;
    esta es la primera fase que efectivamente lo usa."""
    project_dir = get_project_dir(project_id)
    manifest = open_project(project_id)
    if language not in manifest.target_languages:
        manifest.target_languages.append(language)
        manifest.updated_at = dt.datetime.utcnow().isoformat()
        _write_manifest(project_dir, manifest)


def delete_project(project_id: str) -> None:
    project_dir = get_project_dir(project_id)
    shutil.rmtree(project_dir)
    logger.info(f"Proyecto eliminado: {project_id}")


# ----------------------------------------------------------------------
# Backups automaticos (plan v2, seccion 7)
# ----------------------------------------------------------------------
def create_backup(project_id: str) -> Path:
    """Crea un snapshot .zip del proyecto (manifest, config, data.db,
    subtitles/) dentro de su propia carpeta backups/, con rotacion para
    no acumular backups indefinidamente."""
    project_dir = get_project_dir(project_id)
    backups_dir = project_dir / "backups"
    backups_dir.mkdir(exist_ok=True)

    timestamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    backup_path = backups_dir / f"backup_{timestamp}.zip"

    # No incluimos el propio directorio backups/ dentro del zip (evita
    # backups recursivos), ni media/ (el video pesa demasiado para
    # respaldar en cada snapshot; solo se respalda el trabajo editable).
    with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in ("manifest.json", "config.json", "data.db"):
            item_path = project_dir / item
            if item_path.exists():
                zf.write(item_path, arcname=item)
        subtitles_dir = project_dir / "subtitles"
        if subtitles_dir.exists():
            for sub_file in subtitles_dir.rglob("*"):
                if sub_file.is_file():
                    zf.write(sub_file, arcname=str(Path("subtitles") / sub_file.relative_to(subtitles_dir)))

    logger.info(f"Backup creado: {backup_path}")
    _rotate_backups(backups_dir)
    return backup_path


def _rotate_backups(backups_dir: Path) -> None:
    backups = sorted(backups_dir.glob("backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old_backup in backups[MAX_BACKUPS:]:
        old_backup.unlink()
        logger.debug(f"Backup antiguo eliminado por rotacion: {old_backup}")


def list_backups(project_id: str) -> list[dict]:
    project_dir = get_project_dir(project_id)
    backups_dir = project_dir / "backups"
    if not backups_dir.exists():
        return []
    result = []
    for backup_file in sorted(backups_dir.glob("backup_*.zip"), reverse=True):
        stat = backup_file.stat()
        result.append({
            "filename": backup_file.name,
            "size_bytes": stat.st_size,
            "created_at": dt.datetime.fromtimestamp(stat.st_mtime).isoformat(),
        })
    return result


def restore_backup(project_id: str, backup_filename: str) -> None:
    project_dir = get_project_dir(project_id)
    backup_path = project_dir / "backups" / backup_filename
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup no encontrado: {backup_filename}")

    with zipfile.ZipFile(backup_path, "r") as zf:
        zf.extractall(project_dir)

    logger.info(f"Backup restaurado en {project_dir}: {backup_filename}")
