"""KDE: foco del teclado al pasar el ratón sobre el texto (script de KWin).

Con el cursor sobre el cuadro del texto o la barra, la barra recibe el teclado (flechas);
al salir, el foco vuelve a la ventana de antes. La app sola no puede: el cuadro deja pasar
el ratón y Wayland no le dice dónde está el cursor. KWin sí.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


class KWinHoverFocus:
    PLUGIN = "apuntador-hover-focus"
    SCRIPT = Path(__file__).with_name("kwin_hover_focus.js")

    def __init__(self):
        self.active = False
        self._iface = None
        if not sys.platform.startswith("linux") or "KDE" not in os.environ.get("XDG_CURRENT_DESKTOP", ""):
            return
        try:
            from PySide6.QtDBus import QDBusConnection, QDBusInterface
            iface = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting",
                                   QDBusConnection.sessionBus())
            if not iface.isValid():
                return
            iface.call("unloadScript", self.PLUGIN)  # por si quedó de una ejecución anterior
            args = iface.call("loadScript", str(self.SCRIPT), self.PLUGIN).arguments()
            if not args or int(args[0]) < 0:
                return
            iface.call("start")
            self._iface = iface
            self.active = True
        except Exception:  # noqa: BLE001
            pass

    def unload(self) -> None:
        if self.active:
            self._iface.call("unloadScript", self.PLUGIN)
            self.active = False
