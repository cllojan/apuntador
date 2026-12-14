"""Punto de entrada: argumentos, plataforma gráfica y arranque.

    python teleprompter.py [guion.txt]
    python teleprompter.py --cmd toggle     # controla la app ya abierta
"""
from __future__ import annotations

import argparse
import os
import sys

from .actions import COMMANDS  # sin Qt: se puede importar antes de elegir la plataforma


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Teleprompter transparente con seguimiento de voz")
    ap.add_argument("script", nargs="?", help="archivo de texto con el guion")
    ap.add_argument("--model", help="carpeta de un modelo Vosk (por defecto se descarga el pequeño en español)")
    ap.add_argument("--wayland", action="store_true",
                    help="usar Wayland nativo en vez de XWayland (no se mantiene encima)")
    ap.add_argument("--cmd", choices=COMMANDS, help="enviar una orden a la app ya abierta y salir")
    ap.add_argument("--install-menu", action="store_true", help="añadir «Apuntador» al menú de aplicaciones")
    ap.add_argument("--uninstall-menu", action="store_true", help="quitarlo del menú de aplicaciones")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    # En Wayland las apps no pueden ponerse "siempre encima" ni ser click-through de forma
    # fiable; por XWayland (xcb) sí. Hay que decidirlo antes de importar Qt.
    if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY") and not args.wayland:
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    if args.install_menu or args.uninstall_menu:
        from .desktop import launcher
        sys.exit(launcher.install() if args.install_menu else launcher.uninstall())

    from .desktop.ipc import send_command
    if args.cmd:
        sys.exit(send_command(args.cmd))

    from PySide6.QtCore import QLibraryInfo, QTranslator
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from .application import App
    from .constants import DESKTOP_ID, ICON_PATH

    qapp = QApplication(sys.argv[:1])
    # Una sola instancia: si ya hay una abierta (p. ej. al abrirla otra vez desde el menú),
    # se muestra su panel y esta termina.
    if send_command("show", quiet=True) == 0:
        sys.exit(0)
    # La app está en español: los textos propios de Qt (Guardar, Cancelar…) también
    qt_es = QTranslator(qapp)
    if qt_es.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        qapp.installTranslator(qt_es)
    qapp.setApplicationName("Teleprompter")
    qapp.setDesktopFileName(DESKTOP_ID)  # KDE asocia las ventanas a la entrada del menú (icono)
    qapp.setWindowIcon(QIcon(str(ICON_PATH)))
    qapp.setQuitOnLastWindowClosed(False)
    app = App(qapp, args)  # noqa: F841 (debe vivir mientras corre la app)
    sys.exit(qapp.exec())
