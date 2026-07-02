"""
Registro de historial persistente, compartido por todos los servicios
que modifican el contenido de un proyecto (transcripción, traducción,
edición manual...). Ver plan v2, sección 7 "Sistema de proyectos" —
esto es independiente del undo/redo de la sesión actual del editor, que
vive solo en el frontend.
"""
from __future__ import annotations

from app.db.models import HistoryEntry


def log_history(session, action: str, description: str) -> None:
    session.add(HistoryEntry(action=action, description=description))
    session.commit()
