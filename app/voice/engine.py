"""Reconocimiento de voz sin internet con Vosk, en un hilo propio.

Emite ``heard(texto, es_final)`` con lo que va oyendo. No sabe nada del guion salvo su
vocabulario (para restringir lo que reconoce). Para cambiar de motor (Whisper, etc.) basta
con otra clase que emita las mismas señales.
"""
from __future__ import annotations

import json
import queue
import threading

import numpy as np
from PySide6.QtCore import QObject, Signal

from ..constants import MODEL_NAME
from .audio import AutoGain, default_input, open_stream


class VoiceEngine(QObject):
    status = Signal(str)  # mensajes para el usuario
    level = Signal(float)  # nivel del micrófono, 0..1
    heard = Signal(str, bool)  # texto, es_final

    def __init__(self, model_path: str | None = None):
        super().__init__()
        self.model_path = model_path
        self.listening = False
        self.device: int | None = None  # None = el predeterminado
        self.use_grammar = True
        self.auto_gain = True
        self.vocab: list[str] = []
        self._gain = AutoGain()
        self._rebuild = threading.Event()  # rehacer el reconocedor (vocabulario, gramática, salto)
        self._reopen = threading.Event()  # reabrir el micrófono (cambio de dispositivo)
        self._stop = threading.Event()
        self._q: queue.Queue[bytes] = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)

    # API (desde el hilo de la interfaz) -------------------------------------
    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def set_vocab(self, vocab: list[str]):
        self.vocab = vocab
        self._rebuild.set()

    def set_grammar(self, on: bool):
        self.use_grammar = on
        self._rebuild.set()

    def set_device(self, device: int | None):
        self.device = device
        self._reopen.set()

    def reset(self):
        """Empieza a reconocer desde cero (tras saltar a otra parte del guion)."""
        self._rebuild.set()

    # hilo de audio ------------------------------------------------------------
    def _audio_cb(self, data, frames, time_info, status):
        if self.auto_gain:
            samples, peak = self._gain.process(np.frombuffer(data, dtype=np.int16))
            buf = samples.tobytes()
        else:
            buf = bytes(data)
            peak = float(np.abs(np.frombuffer(buf, dtype=np.int16)).max(initial=0))
        self._q.put(buf)
        self.level.emit(min(1.0, peak / 20000))

    def _make_recognizer(self, vosk, model, rate):
        if self.use_grammar and self.vocab:
            grammar = json.dumps(self.vocab + ["[unk]"], ensure_ascii=False)
            return vosk.KaldiRecognizer(model, rate, grammar)
        return vosk.KaldiRecognizer(model, rate)

    def _run(self):
        try:
            import sounddevice as sd
            import vosk
        except Exception as e:  # noqa: BLE001
            self.status.emit(f"Sin voz: falta una dependencia ({e})")
            return
        vosk.SetLogLevel(-1)
        self.status.emit("Cargando modelo de voz… (la primera vez se descarga, ~40 MB)")
        try:
            model = vosk.Model(self.model_path) if self.model_path else vosk.Model(model_name=MODEL_NAME)
        except Exception as e:  # noqa: BLE001
            self.status.emit(f"No se pudo cargar el modelo de voz: {e}")
            return

        while not self._stop.is_set():
            self._reopen.clear()
            try:
                device = self.device if self.device is not None else default_input(sd)
                stream, rate, info = open_stream(sd, device, self._audio_cb)
                self._gain.reset()
            except Exception as e:  # noqa: BLE001
                self.status.emit(f"Error con el micrófono: {e}")
                self._reopen.wait(2)
                continue
            self.status.emit(f"Micrófono listo: {info['name']}")
            with stream:
                self._recognize(vosk, model, rate)
            while not self._q.empty():
                self._q.get_nowait()

    def _recognize(self, vosk, model, rate):
        rec = None
        last_partial = ""
        while not self._stop.is_set() and not self._reopen.is_set():
            try:
                data = self._q.get(timeout=0.2)
            except queue.Empty:
                continue
            if not self.listening:
                rec = None
                continue
            if rec is None or self._rebuild.is_set():
                self._rebuild.clear()
                rec = self._make_recognizer(vosk, model, rate)
                last_partial = ""
            if rec.AcceptWaveform(data):
                text = json.loads(rec.Result()).get("text", "")
                last_partial = ""
                if text:
                    self.heard.emit(text, True)
            else:
                text = json.loads(rec.PartialResult()).get("partial", "")
                if text and text != last_partial:
                    last_partial = text
                    self.heard.emit(text, False)
