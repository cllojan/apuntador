"""Estado de la sesión (no se guarda): lo que las vistas necesitan para pintar sus botones."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class Status(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.playing = False  # escuchando (modo voz) o avanzando (modo automático)
        self.locked = True  # el cuadro del texto deja pasar el ratón
        # OBS (se copia de ObsClient en App)
        self.obs_connected = False
        self.recording = False
        self.rec_paused = False
        self.rec_time = ""  # "HH:MM:SS"
        self.obs_message = ""

    def update(self, **values) -> None:
        for key, value in values.items():
            if not hasattr(self, key):
                raise AttributeError(key)
            setattr(self, key, value)
        self.changed.emit()
