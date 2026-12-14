"""Atajos globales: funcionan aunque la ventana activa sea otra (Canva, VS Code, OBS…).

KDE Plasma: se registran en el servicio de atajos de KDE (KGlobalAccel) por D-Bus, como
hacen las apps de KDE, que avisa con ``globalShortcutPressed`` cuando se pulsa una de las
nuestras. KGlobalAccel NO rechaza combinaciones que ya usa otra app (las daría a las dos),
así que se comprueba antes con ``owner``. Al cerrar la app se desactivan (``unRegister``)
y la tecla queda libre.

Para registrar se usa ``busctl`` (viene con systemd) porque PySide6 no puede enviar listas
de enteros (tipo D-Bus ``ai``). Para escuchar las pulsaciones basta con QtDBus.

Otros escritorios: no disponible (``available`` es False); quedan los atajos dentro de la app
y las órdenes ``--cmd`` para configurarlas en el escritorio.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QKeySequence

from ..actions import BY_ID

COMPONENT = "apuntador"
COMPONENT_NAME = "Apuntador (teleprompter)"
SERVICE = "org.kde.kglobalaccel"
SET_PRESENT, NO_AUTOLOADING = 2, 4  # flags de KGlobalAccel.setShortcut

FREE_KEYS = {f"F{n}" for n in range(1, 36)} | {"Media Play", "Media Pause", "Media Next", "Media Previous",
                                                "Media Stop", "Toggle Media Play/Pause"}


def validate(sequence: str) -> str | None:
    """Motivo por el que una combinación no sirve como atajo global (None si sirve)."""
    seq = QKeySequence(sequence)
    if seq.isEmpty():
        return None
    if seq.count() > 1:
        return "Usa una sola combinación"
    parts = seq.toString(QKeySequence.SequenceFormat.PortableText).split("+")
    key = parts[-1] if parts[-1] else "+"
    has_modifier = any(p in ("Ctrl", "Alt", "Meta") for p in parts[:-1])
    if not has_modifier and key not in FREE_KEYS:
        return "Añade Ctrl, Alt o Meta (una tecla sola dejaría de funcionar al escribir)"
    return None


def key_code(sequence: str) -> int:
    return QKeySequence(sequence)[0].toCombined()


def parse_int_array(busctl_output: str) -> list[int]:
    """'ai 2 123 456' → [123, 456]."""
    parts = busctl_output.split()
    if len(parts) < 2 or parts[0] != "ai":
        return []
    return [int(p) for p in parts[2:2 + int(parts[1])]]


class GlobalShortcuts(QObject):
    activated = Signal(str)  # id de la acción

    def __init__(self, component: str = COMPONENT):
        super().__init__()
        self.component = component
        self._registered: set[str] = set()
        self._listening = False
        self.available = (sys.platform.startswith("linux")
                          and "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "")
                          and shutil.which("busctl") is not None
                          and self._call("call", "/kglobalaccel", "org.freedesktop.DBus.Peer", "Ping") is not None)

    # API ---------------------------------------------------------------------------
    def apply(self, shortcuts: dict[str, str]) -> dict[str, str]:
        """Aplica {acción: "Ctrl+Alt+X"}. Las acciones que no estén se quitan.
        Devuelve {acción: problema} para las que no se pudieron asignar."""
        if not self.available:
            return {}
        errors: dict[str, str] = {}
        for action_id in sorted(self._registered - set(shortcuts)):
            self._set(action_id, [])
            self._busctl("unRegister", "as", *self._action_id(action_id))
            self._registered.discard(action_id)
        for action_id, sequence in shortcuts.items():
            if action_id not in BY_ID:
                continue
            problem = validate(sequence)
            if problem:
                errors[action_id] = problem
                continue
            # KGlobalAccel no rechaza combinaciones de otras apps (las dejaría a las dos):
            # se comprueba antes
            owner = self.owner(sequence)
            if owner:
                errors[action_id] = f"Ya la usa {owner}"
                continue
            wanted = [key_code(sequence)]
            self._busctl("doRegister", "as", *self._action_id(action_id))
            self._registered.add(action_id)
            if self._set(action_id, wanted) != wanted:
                errors[action_id] = "KDE no aceptó la combinación"
                self._set(action_id, [])
        self._listen()
        return errors

    def release(self):
        """Desactiva todos (al cerrar la app): las teclas quedan libres para otras apps."""
        for action_id in sorted(self._registered):
            self._busctl("unRegister", "as", *self._action_id(action_id))
        self._registered.clear()

    def owner(self, sequence: str) -> str | None:
        """Nombre de la acción y la app que ya usan esa combinación."""
        out = self._busctl("getGlobalShortcutsByKey", "i", str(key_code(sequence)))
        # a(ssssssaiai): (acción, nombre acción, componente, nombre componente, contexto, nombre contexto, …)
        names = _strings(out or "")
        if len(names) < 4 or names[2] == self.component:
            return None
        action, app = names[1], names[3]
        return app if action in (app, "") else f"{app} («{action}»)"

    # internos ----------------------------------------------------------------------
    def _action_id(self, action_id: str) -> list[str]:
        return ["4", self.component, action_id, COMPONENT_NAME, BY_ID[action_id].label]

    def _set(self, action_id: str, keys: list[int]) -> list[int]:
        out = self._busctl("setShortcut", "asaiu", *self._action_id(action_id), str(len(keys)),
                           *map(str, keys), str(SET_PRESENT | NO_AUTOLOADING))
        return parse_int_array(out or "")

    def _busctl(self, method: str, signature: str, *args: str) -> str | None:
        return self._call("call", "/kglobalaccel", "org.kde.KGlobalAccel", method, signature, *args)

    def _call(self, verb: str, *args: str) -> str | None:
        cmd = ["busctl", "--user", verb, SERVICE, *args]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout.strip() if r.returncode == 0 else None

    def _listen(self):
        if self._listening or not self._registered:
            return
        from PySide6.QtDBus import QDBusConnection
        path = "/component/" + self.component.replace("-", "_")
        self._listening = QDBusConnection.sessionBus().connect(
            SERVICE, path, "org.kde.kglobalaccel.Component", "globalShortcutPressed",
            self, "1_on_pressed(QString,QString,qlonglong)")

    @Slot(str, str, "qlonglong")
    def _on_pressed(self, component: str, action_id: str, _timestamp: int):
        if component == self.component:
            self.activated.emit(action_id)


def _strings(busctl_output: str) -> list[str]:
    """Cadenas entre comillas de una salida de busctl."""
    out, cur, inside, escaped = [], [], False, False
    for ch in busctl_output:
        if inside:
            if escaped:
                cur.append(ch)
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                out.append("".join(cur))
                cur, inside = [], False
            else:
                cur.append(ch)
        elif ch == '"':
            inside = True
    return out
