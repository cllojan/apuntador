"""ObsClient contra un OBS falso que habla obs-websocket v5 (no toca el OBS de verdad)."""
import json
import unittest

from PySide6.QtCore import QCoreApplication, QElapsedTimer, QObject
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketProtocol, QWebSocketServer

from app.desktop.obs import ENABLE_HINT, ObsClient, ObsConfig, auth_string

PASSWORD = "secreto"


def wait_until(condition, timeout_ms=3000) -> bool:
    timer = QElapsedTimer()
    timer.start()
    while not condition() and timer.elapsed() < timeout_ms:
        QCoreApplication.processEvents()
    return condition()


class FakeObs(QObject):
    """Servidor mínimo: autenticación, GetRecordStatus y Start/Stop/Pause/ResumeRecord."""

    SALT, CHALLENGE = "sal123", "reto456"

    def __init__(self, password=PASSWORD):
        super().__init__()
        self.password = password
        self.recording = self.paused = False
        self.requests: list[str] = []
        self.server = QWebSocketServer("obs-falso", QWebSocketServer.SslMode.NonSecureMode, self)
        self.server.listen(QHostAddress.SpecialAddress.LocalHost, 0)
        self.port = self.server.serverPort()
        self.server.newConnection.connect(self._on_connection)
        self.sock = None

    def _send(self, op, d):
        self.sock.sendTextMessage(json.dumps({"op": op, "d": d}))

    def _on_connection(self):
        self.sock = self.server.nextPendingConnection()
        self.sock.textMessageReceived.connect(self._on_message)
        self._send(0, {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1,
                       "authentication": {"salt": self.SALT, "challenge": self.CHALLENGE}})

    def _on_message(self, text):
        msg = json.loads(text)
        op, d = msg["op"], msg["d"]
        if op == 1:
            if d.get("authentication") != auth_string(self.password, self.SALT, self.CHALLENGE):
                self.sock.close(QWebSocketProtocol.CloseCode(4009), "Authentication failed.")
                return
            self._send(2, {"negotiatedRpcVersion": 1})
        elif op == 6:
            self._on_request(d["requestType"], d["requestId"])

    def _on_request(self, kind, request_id):
        self.requests.append(kind)
        ok, data = True, {}
        if kind == "GetRecordStatus":
            data = {"outputActive": self.recording, "outputPaused": self.paused,
                    "outputTimecode": "00:01:23.456" if self.recording else "00:00:00.000"}
        elif kind == "StartRecord":
            ok = not self.recording
            self.recording = True
        elif kind == "StopRecord":
            self.recording = self.paused = False
        elif kind in ("PauseRecord", "ResumeRecord"):
            self.paused = kind == "PauseRecord"
        status = {"result": ok, "code": 100 if ok else 500}
        if not ok:
            status["comment"] = "Ya se está grabando"
        self._send(7, {"requestType": kind, "requestId": request_id, "requestStatus": status,
                       "responseData": data})
        if ok and kind != "GetRecordStatus":
            self._send(5, {"eventType": "RecordStateChanged", "eventIntent": 64,
                           "eventData": {"outputActive": self.recording}})


class ObsClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QCoreApplication.instance() or QCoreApplication([])

    def client_for(self, fake, password=PASSWORD, enabled=True):
        client = ObsClient(load_config=lambda: ObsConfig(enabled, fake.port, password))
        self.addCleanup(client.set_enabled, False)
        client.set_enabled(True)
        return client

    def test_record_pause_resume_stop(self):
        fake = FakeObs()
        obs = self.client_for(fake)
        self.assertTrue(wait_until(lambda: obs.connected), obs.message)
        self.assertFalse(obs.recording)

        obs.start_record()
        self.assertTrue(wait_until(lambda: obs.recording))
        self.assertEqual(obs.timecode, "00:01:23")

        obs.toggle_pause()
        self.assertTrue(wait_until(lambda: obs.paused))
        obs.toggle_pause()
        self.assertTrue(wait_until(lambda: not obs.paused))
        self.assertIn("ResumeRecord", fake.requests)

        obs.stop_record()
        self.assertTrue(wait_until(lambda: not obs.recording))

    def test_error_from_obs_is_shown(self):
        fake = FakeObs()
        fake.recording = True
        obs = self.client_for(fake)
        self.assertTrue(wait_until(lambda: obs.recording))
        obs.start_record()
        self.assertTrue(wait_until(lambda: "Ya se está grabando" in obs.message))

    def test_wrong_password(self):
        fake = FakeObs()
        obs = self.client_for(fake, password="otra")
        self.assertTrue(wait_until(lambda: "contraseña" in obs.message))
        self.assertFalse(obs.connected)

    def test_server_disabled_in_obs(self):
        obs = self.client_for(FakeObs(), enabled=False)
        self.assertEqual(obs.message, ENABLE_HINT)

    def test_obs_closed(self):
        fake = FakeObs()
        fake.server.close()  # nadie escucha en ese puerto
        obs = self.client_for(fake)
        self.assertTrue(wait_until(lambda: obs.message == "OBS no está abierto"))

    def test_obs_closes_while_connected(self):
        fake = FakeObs()
        obs = self.client_for(fake)
        self.assertTrue(wait_until(lambda: obs.connected))
        fake.sock.close()
        self.assertTrue(wait_until(lambda: not obs.connected))
        self.assertEqual(obs.message, "OBS no está abierto")


if __name__ == "__main__":
    unittest.main()
