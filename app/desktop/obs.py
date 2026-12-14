"""OBS: grabar, pausar y detener desde el teleprompter.

Usa obs-websocket v5, que viene dentro de OBS (≥ 28). Hay que activarlo una vez en OBS:
Herramientas → Ajustes del servidor WebSocket → Activar servidor WebSocket.

El puerto y la contraseña se leen de la configuración de OBS, así que no hay que escribir
nada. La conexión se reintenta sola cada pocos segundos: cuando OBS se abre, aparecen los
botones; cuando se cierra, desaparecen.

Protocolo: https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QAbstractSocket
from PySide6.QtWebSockets import QWebSocket

# códigos de operación del protocolo
OP_HELLO, OP_IDENTIFY, OP_IDENTIFIED, OP_EVENT, OP_REQUEST, OP_RESPONSE = 0, 1, 2, 5, 6, 7
EVENTS_OUTPUTS = 1 << 6  # suscripción a eventos de grabación/emisión
CLOSE_AUTH_FAILED = 4009

RETRY_MS = 3000  # cada cuánto se intenta conectar si OBS no está
POLL_MS = 1000  # cada cuánto se pide el tiempo de grabación mientras se graba

ENABLE_HINT = "Activa el servidor en OBS: Herramientas → Ajustes del servidor WebSocket"


@dataclass
class ObsConfig:
    enabled: bool
    port: int
    password: str | None  # None si OBS no pide contraseña


def obs_config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", ""))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"


def read_obs_config() -> ObsConfig | None:
    try:
        d = json.loads(obs_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    password = d.get("server_password") if d.get("auth_required") else None
    return ObsConfig(bool(d.get("server_enabled")), int(d.get("server_port", 4455)), password)


def auth_string(password: str, salt: str, challenge: str) -> str:
    """Respuesta al reto de autenticación de obs-websocket."""
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class ObsClient(QObject):
    changed = Signal()  # cambió connected / recording / paused / timecode / message

    def __init__(self, load_config: Callable[[], ObsConfig | None] = read_obs_config,
                 host: str = "127.0.0.1"):
        super().__init__()
        self._load_config = load_config
        self._host = host
        self._password: str | None = None
        self.connected = False
        self.recording = False
        self.paused = False
        self.timecode = ""  # "HH:MM:SS"
        self.message = ""

        self._ws = QWebSocket()
        self._ws.textMessageReceived.connect(self._on_message)
        self._ws.disconnected.connect(self._on_disconnected)
        self._retry = QTimer(self)
        self._retry.setInterval(RETRY_MS)
        self._retry.timeout.connect(self._try_connect)
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(lambda: self._request("GetRecordStatus"))

    # API ----------------------------------------------------------------------------
    def set_enabled(self, on: bool):
        if on:
            self._retry.start()
            self._try_connect()
        else:
            self._retry.stop()
            self._ws.abort()
            self._reset("")

    def start_record(self):
        self._request("StartRecord")

    def stop_record(self):
        self._request("StopRecord")

    def toggle_pause(self):
        self._request("ResumeRecord" if self.paused else "PauseRecord")

    # conexión -------------------------------------------------------------------------
    def _try_connect(self):
        if self._ws.state() != QAbstractSocket.SocketState.UnconnectedState:
            return
        cfg = self._load_config()  # se relee: el usuario puede activar el servidor después
        if cfg is None:
            self._set_message("No se encontró la configuración de OBS")
        elif not cfg.enabled:
            self._set_message(ENABLE_HINT)
        else:
            self._password = cfg.password
            self._ws.open(QUrl(f"ws://{self._host}:{cfg.port}"))

    def _on_disconnected(self):
        if self._ws.closeCode().value == CLOSE_AUTH_FAILED:  # el enum de Qt no es int
            self._reset("La contraseña de OBS no coincide")
        else:
            self._reset("OBS no está abierto")

    def _reset(self, message: str):
        self._poll.stop()
        self.connected = self.recording = self.paused = False
        self.timecode = ""
        self.message = message
        self.changed.emit()

    def _set_message(self, message: str):
        if message != self.message:
            self.message = message
            self.changed.emit()

    # mensajes ---------------------------------------------------------------------------
    def _send(self, op: int, data: dict):
        self._ws.sendTextMessage(json.dumps({"op": op, "d": data}))

    def _request(self, request_type: str):
        if self.connected:
            self._send(OP_REQUEST, {"requestType": request_type, "requestId": uuid.uuid4().hex,
                                    "requestData": {}})

    def _on_message(self, text: str):
        msg = json.loads(text)
        op, d = msg.get("op"), msg.get("d", {})
        if op == OP_HELLO:
            self._identify(d)
        elif op == OP_IDENTIFIED:
            self.connected = True
            self._set_message("OBS conectado")
            self._request("GetRecordStatus")
        elif op == OP_EVENT and d.get("eventType") == "RecordStateChanged":
            self._request("GetRecordStatus")  # se lee el estado completo en vez de interpretar el evento
        elif op == OP_RESPONSE:
            self._on_response(d)

    def _identify(self, hello: dict):
        ident = {"rpcVersion": 1, "eventSubscriptions": EVENTS_OUTPUTS}
        auth = hello.get("authentication")
        if auth:
            if not self._password:
                self._set_message("OBS pide contraseña y no se encontró en su configuración")
                self._ws.close()
                return
            ident["authentication"] = auth_string(self._password, auth["salt"], auth["challenge"])
        self._send(OP_IDENTIFY, ident)

    def _on_response(self, d: dict):
        status = d.get("requestStatus", {})
        if not status.get("result"):
            self._set_message(f"OBS: {status.get('comment') or 'no se pudo hacer ' + d.get('requestType', '')}")
            return
        if d.get("requestType") == "GetRecordStatus":
            data = d.get("responseData", {})
            self.recording = bool(data.get("outputActive"))
            self.paused = bool(data.get("outputPaused"))
            self.timecode = str(data.get("outputTimecode", ""))[:8]
            if self.recording:
                self._poll.start()
            else:
                self._poll.stop()
            self.changed.emit()
