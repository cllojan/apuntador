"""Seguimiento de la voz: sabe por qué palabra del guion vas a partir de lo que se oye.

No conoce Qt ni el micrófono: recibe listas de palabras oídas y mueve ``pos``.
Las pruebas están en ``tests/test_tracker.py`` y el simulador en ``tools/simular_voz.py``.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from functools import lru_cache

from .script import Token, normalize


@lru_cache(maxsize=20000)
def similar(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) <= 3 or len(b) <= 3:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


class Tracker:
    """Sabe por qué palabra del guion vas, comparando lo que oye con el texto."""

    LOOK_BACK = 4
    LOOK_AHEAD = 40

    def __init__(self, tokens: list[Token]):
        # índices de tokens que se pueden decir en voz alta
        self.token_idx = [i for i, t in enumerate(tokens) if t.kind == "word" and t.norm]
        self.words = [tokens[i].norm for i in self.token_idx]
        self.pos = 0  # índice (en self.words) de la próxima palabra a leer

    @property
    def current_token(self) -> int:
        if self.pos < len(self.token_idx):
            return self.token_idx[self.pos]
        return 10**9

    def set_token(self, token_index: int) -> None:
        """Coloca la posición en la primera palabra legible desde token_index."""
        for k, ti in enumerate(self.token_idx):
            if ti >= token_index:
                self.pos = k
                return
        self.pos = len(self.words)

    def _align(self, tail: list[str], j: int) -> int:
        """Cuántas palabras oídas coinciden con el guion terminando en j (permite saltos)."""
        i, k, score = len(tail) - 1, j, 0
        floor = max(0, j - len(tail) - 4)
        while i >= 0 and k >= floor:
            if similar(tail[i], self.words[k]):
                score += 1
                i -= 1
                k -= 1
            elif k - 1 >= floor and similar(tail[i], self.words[k - 1]):
                k -= 1  # el lector se saltó una palabra del guion
            else:
                i -= 1  # palabra oída que no está en el guion
        return score

    ANCHORS = 3  # también se ancla en la penúltima/antepenúltima palabra oída
    RECENT = 8  # palabras ya leídas que se consideran "recientes"

    def _consumed(self, heard: list[str]) -> int:
        """Índice de la última palabra oída que ya encaja con lo recién leído (-1 si ninguna)."""
        lo = max(0, self.pos - self.RECENT)
        hi = min(len(self.words), self.pos + 15)
        for i in range(len(heard) - 1, -1, -1):
            prefix = heard[: i + 1]
            back = max((self._align(prefix, k) for k in range(lo, self.pos)
                        if similar(heard[i], self.words[k])), default=0)
            if back < min(2, i + 1):
                continue
            # Frases simétricas ("la mitad izquierda" / "la mitad derecha"): si encaja mejor
            # por delante, la palabra es nueva. En empate, solo si lo de delante es la
            # continuación inmediata (si no, una palabra repetida haría saltar el texto).
            fwd, fwd_dist = 0, hi
            for k in range(self.pos, hi):
                if similar(heard[i], self.words[k]):
                    score = self._align(prefix, k)
                    if score > fwd or (score == fwd and k - self.pos < fwd_dist):
                        fwd, fwd_dist = score, k - self.pos
            if back > fwd or (back == fwd and fwd_dist > 2):
                return i
        return -1

    def update(self, heard: list[str]) -> bool:
        full = [w for w in (normalize(h) for h in heard[-10:]) if w]
        if not full or not self.words:
            return False
        lo = max(0, self.pos - self.LOOK_BACK)
        # Se busca en todo lo que queda (exigiendo más cuanto más lejos): así, si con ruido
        # se queda atrás, se recupera en cuanto oye una frase reconocible.
        hi = len(self.words)
        best_j, best_val = None, float("-inf")
        # Los parciales repiten la frase entera: lo que ya coincide con lo recién leído
        # no es nuevo y no debe servir de ancla (si no, una palabra vieja que se repite
        # más adelante en el guion haría saltar el texto).
        consumed = self._consumed(full)
        # La última palabra de un resultado parcial suele estar a medio decir o mal
        # reconocida: si no encaja, se prueba con las anteriores (con una pequeña penalización).
        for a in range(min(self.ANCHORS, len(full) - 1 - consumed)):
            tail = full[consumed + 1 : len(full) - a][-8:]
            last = tail[-1]
            first_ahead = True  # ¿es la primera vez que aparece esta palabra desde pos?
            for j in range(lo, hi):
                if not similar(last, self.words[j]):
                    continue
                dist = j - self.pos
                distinctive = first_ahead and dist >= 0 and len(last) >= 7
                if dist >= 0:
                    first_ahead = False
                score = self._align(tail, j)
                if -1 <= dist <= 2 and (len(last) > 2 or dist == 0):
                    needed = 1
                elif 0 <= dist <= 15 and distinctive:
                    needed = 1  # palabra larga y la primera que aparece por delante
                elif 0 <= dist <= 12:
                    needed = 2
                elif dist <= self.LOOK_AHEAD:
                    needed = 3
                else:
                    needed = 4
                if score < needed:
                    continue
                val = score - abs(dist) * 0.05 - a * 0.5
                if val > best_val:
                    best_j, best_val = j, val
            if best_j is not None and a == 0:
                break  # la última palabra ya encaja: no hace falta mirar atrás
        if best_j is None or best_j + 1 == self.pos:
            return False
        if best_j + 1 < self.pos and best_val < 3:
            return False  # no retroceder por una coincidencia débil
        self.pos = best_j + 1
        return True
