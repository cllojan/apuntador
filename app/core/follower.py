"""Pegamento entre el reconocedor de voz y el Tracker.

El reconocedor emite resultados parciales (la frase que se está diciendo, que va creciendo)
y finales (frase terminada). Aquí se juntan con las últimas palabras de la frase anterior,
para que el Tracker tenga contexto al empezar una frase nueva.
"""
from __future__ import annotations

from .tracker import Tracker


class SpeechFollower:
    CONTEXT_WORDS = 6  # palabras de la frase anterior que se conservan
    SHOWN_WORDS = 10  # palabras que se muestran como "Oído:" en el panel

    def __init__(self, tracker: Tracker):
        self.tracker = tracker
        self.context: list[str] = []
        self.heard: list[str] = []  # lo último oído (para mostrarlo)

    def feed(self, text: str, final: bool, track: bool = True) -> bool:
        """Procesa un resultado del reconocedor. Devuelve True si la posición cambió."""
        words = [w for w in text.split() if w != "[unk]"]
        seq = self.context + words
        if final:
            self.context = seq[-self.CONTEXT_WORDS:]
        self.heard = seq[-self.SHOWN_WORDS:]
        return track and self.tracker.update(seq)

    def reset(self) -> None:
        """Olvida el contexto (tras saltar a mano a otra parte del guion)."""
        self.context = []
