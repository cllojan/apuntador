"""Ocultar ventanas de las grabaciones y de compartir pantalla.

- Windows: lo hace la app con SetWindowDisplayAffinity (esta función).
- KDE Plasma: una regla de KWin ("Ocultar de las capturas y grabaciones de la pantalla")
  para las ventanas con "Teleprompter" en el título. Está en ~/.config/kwinrulesrc.
"""
from __future__ import annotations

import sys

WDA_EXCLUDEFROMCAPTURE = 0x11


def exclude_from_capture(widget) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), WDA_EXCLUDEFROMCAPTURE)
        except Exception:  # noqa: BLE001
            pass
