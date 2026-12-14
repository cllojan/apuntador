"""Micrófono: elección del dispositivo, apertura del flujo y ganancia automática."""
from __future__ import annotations

import sys

import numpy as np

SAMPLE_RATE = 16000  # la que usa el modelo de Vosk
BLOCK_SECONDS = 0.1


class AutoGain:
    """Ganancia automática: los micrófonos de portátil llegan muy bajos y Vosk entonces solo
    reconoce si se habla fuerte. Sigue el pico de la voz (sube rápido, baja despacio) y
    amplifica para que ronde TARGET, sin pasar de MAX_GAIN."""

    TARGET = 14000.0
    MAX_GAIN = 20.0
    DECAY = 0.985  # por bloque de 0,1 s

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.envelope = 1000.0

    def process(self, samples: np.ndarray) -> tuple[np.ndarray, float]:
        """int16 → (int16 amplificado, pico resultante)."""
        x = samples.astype(np.float32)
        peak = float(np.abs(x).max()) if x.size else 0.0
        self.envelope = max(peak, self.envelope * self.DECAY, 1.0)
        gain = min(self.MAX_GAIN, max(1.0, self.TARGET / self.envelope))
        return np.clip(x * gain, -32768, 32767).astype(np.int16), peak * gain


def input_devices(sd) -> list[tuple[int, str]]:
    """(índice, nombre) de los dispositivos con entrada de audio."""
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]


def default_input(sd) -> int | None:
    """En Linux, el dispositivo ALSA 'pipewire' (o 'pulse'/'default') en vez de la tarjeta
    directa: respeta el micrófono elegido en el sistema y no le quita la tarjeta a OBS."""
    if sys.platform.startswith("linux"):
        names = dict((name, i) for i, name in input_devices(sd))
        for name in ("pipewire", "pulse", "default"):
            if name in names:
                return names[name]
    return None


def open_stream(sd, device: int | None, callback):
    """Pide 16 kHz; si el dispositivo no lo admite, usa su frecuencia nativa.
    Devuelve (stream, frecuencia, info del dispositivo)."""
    info = sd.query_devices(device, "input")
    rates = [SAMPLE_RATE, int(info["default_samplerate"])]
    for rate in rates:
        try:
            stream = sd.RawInputStream(samplerate=rate, blocksize=int(rate * BLOCK_SECONDS), device=device,
                                       dtype="int16", channels=1, callback=callback)
            return stream, rate, info
        except Exception:  # noqa: BLE001
            if rate == rates[-1]:
                raise
    raise RuntimeError("sin frecuencia válida")
