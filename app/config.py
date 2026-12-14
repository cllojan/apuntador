"""Ajustes del usuario: valores por defecto, límites y persistencia.

Para añadir un ajuste: un campo en ``Prefs`` (y su rango en ``RANGES`` si es numérico).
Se guarda y se carga solo. Quien necesite reaccionar a un cambio escucha
``Settings.changed`` (emite el nombre del ajuste).
"""
from __future__ import annotations

from dataclasses import dataclass, fields

from PySide6.QtCore import QObject, QSettings, Signal


@dataclass
class Prefs:
    font_size: int = 40  # puntos
    speed: int = 60  # píxeles por segundo (modo automático)
    bg_opacity: int = 45  # % de opacidad del fondo del texto
    reading_line: int = 30  # altura de la línea de lectura, % de la ventana
    mirror: bool = False  # texto en espejo (cristal de teleprompter)
    mode: str = "voz"  # "voz" | "auto" | "manual"
    grammar: bool = True  # Vosk reconoce solo palabras del guion
    auto_gain: bool = True  # ganancia automática del micrófono
    show_bar: bool = True  # botones bajo el cuadro del texto
    obs: bool = True  # conectar con OBS para grabar/pausar/detener


RANGES = {
    "font_size": (14, 110),
    "speed": (5, 300),
    "bg_opacity": (0, 100),
    "reading_line": (10, 70),
}

MODES = {"voz": "Voz (sigue lo que dices)", "auto": "Automático (velocidad fija)", "manual": "Manual"}


def _coerce(raw, default):
    if isinstance(default, bool):
        return raw in (True, "true", "1", 1)
    return type(default)(raw)


class Settings(QObject):
    changed = Signal(str)  # nombre del ajuste que cambió

    def __init__(self):
        super().__init__()
        # "teleapp" era el nombre anterior del paquete; se mantiene para no perder los ajustes guardados
        self._qs = QSettings("teleapp", "teleprompter")
        self.prefs = Prefs()
        for f in fields(Prefs):
            default = getattr(self.prefs, f.name)
            try:
                setattr(self.prefs, f.name, _coerce(self._qs.value(f.name, default), default))
            except (TypeError, ValueError):
                pass  # valor guardado corrupto: se queda el de por defecto

    def set(self, key: str, value) -> None:
        if key in RANGES:
            lo, hi = RANGES[key]
            value = max(lo, min(hi, value))
        if getattr(self.prefs, key) == value:
            return
        setattr(self.prefs, key, value)
        self._qs.setValue(key, value)
        self.changed.emit(key)

    def nudge(self, key: str, delta: int) -> None:
        self.set(key, getattr(self.prefs, key) + delta)

    # Atajos globales {acción: "Ctrl+Alt+X"} (se configuran en la ventana "Atajos de teclado")
    GLOBAL_SHORTCUTS_GROUP = "atajos_globales"

    def global_shortcuts(self) -> dict[str, str]:
        self._qs.beginGroup(self.GLOBAL_SHORTCUTS_GROUP)
        result = {k: str(self._qs.value(k)) for k in self._qs.childKeys() if self._qs.value(k)}
        self._qs.endGroup()
        return result

    def set_global_shortcuts(self, shortcuts: dict[str, str]) -> None:
        self._qs.remove(self.GLOBAL_SHORTCUTS_GROUP)
        self._qs.beginGroup(self.GLOBAL_SHORTCUTS_GROUP)
        for action_id, sequence in shortcuts.items():
            self._qs.setValue(action_id, sequence)
        self._qs.endGroup()
        self.changed.emit("global_shortcuts")

    # Datos que no son preferencias (geometría de la ventana, último guion…)
    def load(self, key: str, default=None):
        return self._qs.value(key, default)

    def save(self, key: str, value) -> None:
        self._qs.setValue(key, value)
