"""Genera el guion leído con voz sintética (Piper, sin internet) para tools/simular_voz.py.

Piper (piper-tts) está en requirements.txt. La primera vez, descarga una voz (~60 MB):

    .venv/bin/python -m piper_tts.download_voices --download-dir ~/.cache/piper es_MX-claude-high
    .venv/bin/python tools/generar_audio.py guion.txt ~/.cache/piper/es_MX-claude-high.onnx /tmp/sim

Deja en la carpeta de salida ``lineas.wav`` y ``marcas.json`` (cuándo empieza cada línea).
"""
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np
from piper_tts import PiperVoice

PAUSE_EMPTY_LINE = 0.4  # s
PAUSE_BETWEEN_LINES = 0.15  # s


def main(script_path: str, voice_path: str, out_dir: str):
    voice = PiperVoice.load(voice_path)
    sr = voice.config.sample_rate
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    chunks, marks, t = [], [], 0.0
    for n, line in enumerate(Path(script_path).read_text(encoding="utf-8").split("\n")):
        text = re.sub(r"\[[^\]]*\]", "", line).strip()  # las notas no se leen
        if not text:
            chunks.append(np.zeros(int(sr * PAUSE_EMPTY_LINE), np.int16))
            t += PAUSE_EMPTY_LINE
            continue
        audio = np.concatenate([c.audio_int16_array for c in voice.synthesize(text)])
        marks.append({"line": n, "start": t, "text": text})
        chunks += [audio, np.zeros(int(sr * PAUSE_BETWEEN_LINES), np.int16)]
        t += len(audio) / sr + PAUSE_BETWEEN_LINES
    with wave.open(str(out / "lineas.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.concatenate(chunks).tobytes())
    (out / "marcas.json").write_text(json.dumps(marks, ensure_ascii=False), encoding="utf-8")
    print(f"{t:.0f} s de audio, {len(marks)} líneas → {out}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
