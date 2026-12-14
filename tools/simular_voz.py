"""Simula una lectura del guion y mide qué tan bien lo sigue el teleprompter.

Pasa el audio de tools/generar_audio.py (ensuciado: volumen bajo + ruido, como un micrófono
malo) por el mismo camino que la app: ganancia → Vosk con gramática → SpeechFollower/Tracker.
Mide el retraso (palabras que el texto va por detrás de la lectura) y el adelanto.

    .venv/bin/python tools/simular_voz.py guion.txt /tmp/sim --vol 0.1 --noise 600

Úsalo antes y después de tocar el Tracker para comparar.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.constants import MODEL_NAME  # noqa: E402
from app.core import ScriptDocument, SpeechFollower, Tracker  # noqa: E402
from app.voice.audio import AutoGain  # noqa: E402

RATE = 16000
BLOCK = 1600  # 0,1 s, como la app


def load_audio(path: Path, vol: float, noise: float) -> np.ndarray:
    with wave.open(str(path)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    x = np.interp(np.arange(0, len(x), sr / RATE), np.arange(len(x)), x)  # → 16 kHz
    x = x * vol + np.random.default_rng(0).normal(0, noise, len(x))
    return np.clip(x, -32768, 32767).astype(np.int16)


def true_position(doc: ScriptDocument, tracker: Tracker, marks: list[dict]):
    """Función t → posición real (en palabras), interpolando dentro de cada línea."""
    line_of, line = [], 0
    for tok in doc.tokens:
        line += tok.kind == "break"
        line_of.append(line)
    first_word: dict[int, int] = {}
    for k, ti in enumerate(tracker.token_idx):
        first_word.setdefault(line_of[ti], k)

    def at(t: float) -> float:
        started = [m for m in marks if m["start"] <= t]
        if not started:
            return 0
        i = len(started) - 1
        cur = started[-1]
        end = marks[i + 1]["start"] - 0.4 if i + 1 < len(marks) else cur["start"] + 5
        frac = min(1, (t - cur["start"]) / max(0.1, end - cur["start"]))
        return first_word[cur["line"]] + len(cur["text"].split()) * frac
    return at


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("audio_dir")
    ap.add_argument("--vol", type=float, default=0.12, help="volumen relativo (micro débil)")
    ap.add_argument("--noise", type=float, default=300, help="RMS del ruido de fondo")
    ap.add_argument("--no-gain", action="store_true")
    ap.add_argument("--no-grammar", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    import vosk
    vosk.SetLogLevel(-1)
    doc = ScriptDocument.from_file(Path(a.script))
    tracker = Tracker(doc.tokens)
    follower = SpeechFollower(tracker)
    audio_dir = Path(a.audio_dir)
    marks = json.loads((audio_dir / "marcas.json").read_text(encoding="utf-8"))
    real = true_position(doc, tracker, marks)
    x = load_audio(audio_dir / "lineas.wav", a.vol, a.noise)

    model = vosk.Model(model_name=MODEL_NAME)
    rec = (vosk.KaldiRecognizer(model, RATE) if a.no_grammar else
           vosk.KaldiRecognizer(model, RATE, json.dumps(doc.vocabulary + ["[unk]"], ensure_ascii=False)))
    gain = None if a.no_gain else AutoGain()
    lags, last_partial = [], ""
    t0 = time.perf_counter()
    for b in range(0, len(x) - BLOCK, BLOCK):
        block = x[b:b + BLOCK]
        if gain:
            block, _ = gain.process(block)
        if rec.AcceptWaveform(block.tobytes()):
            text, final = json.loads(rec.Result()).get("text", ""), True
            last_partial = ""
        else:
            text, final = json.loads(rec.PartialResult()).get("partial", ""), False
            text, last_partial = (text, text) if text != last_partial else ("", last_partial)
        t = b / RATE
        if text:
            follower.feed(text, final)
            if a.verbose and final:
                print(f"{t:6.1f}s pos={tracker.pos:3d} real={real(t):5.0f} | {text}")
        if marks[0]["start"] < t < marks[-1]["start"]:
            lags.append(real(t) - tracker.pos)
    lags = np.array(lags)
    print(f"vol={a.vol} ruido={a.noise} ganancia={'no' if a.no_gain else 'sí'} | "
          f"final {tracker.pos}/{len(tracker.words)} | retraso medio {lags.mean():.1f}, "
          f"p90 {np.percentile(lags, 90):.1f}, máx {lags.max():.0f}, adelanto máx {-lags.min():.0f} | "
          f"CPU {time.perf_counter() - t0:.0f}s para {len(x) / RATE:.0f}s de audio")


if __name__ == "__main__":
    main()
