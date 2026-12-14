"""Órdenes externas: ``teleprompter.py --cmd <acción>`` controla la app ya abierta.

Sirve para asignar atajos del escritorio (Wayland no deja a las apps capturar teclas
globales). La orden es el id de una acción de ``actions.py``.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..constants import SERVER_NAME


class CommandServer(QObject):
    command = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        QLocalServer.removeServer(SERVER_NAME)
        self._server.listen(SERVER_NAME)
        self._server.newConnection.connect(self._on_connection)

    def _on_connection(self):
        sock = self._server.nextPendingConnection()
        sock.waitForReadyRead(500)
        cmd = bytes(sock.readAll()).decode().strip()
        sock.disconnectFromServer()
        if cmd:
            self.command.emit(cmd)


def send_command(cmd: str, quiet: bool = False) -> int:
    """Envía una orden a la app abierta. Devuelve 1 si no hay ninguna abierta."""
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])  # noqa: F841
    s = QLocalSocket()
    s.connectToServer(SERVER_NAME)
    if not s.waitForConnected(1000):
        if not quiet:
            print("El teleprompter no está abierto.")
        return 1
    s.write(cmd.encode())
    s.flush()
    s.waitForBytesWritten(1000)
    s.disconnectFromServer()
    return 0
