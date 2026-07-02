"""
Configuración central de SubForge Backend.

Todas las rutas y parámetros ajustables viven aquí para que el resto del
código nunca tenga que adivinar dónde está algo.
"""
from __future__ import annotations

import os
from pathlib import Path
from functools import lru_cache

from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "SubForge Backend"
    api_host: str = "127.0.0.1"
    api_port: int = 8756

    # Carpeta raíz de datos de la app (modelos, proyectos, cache, logs).
    # Por defecto usa una carpeta local de desarrollo; en producción
    # Electron la sobreescribe apuntando a %APPDATA%/SubForge.
    data_dir: Path = Path(os.environ.get("SUBFORGE_DATA_DIR", Path.home() / ".subforge"))

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def temp_dir(self) -> Path:
        return self.data_dir / "temp"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.models_dir, self.projects_dir, self.temp_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
