"""Parseo del guion y seguimiento de la voz (sin dependencias de Qt)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

NOTE_RE = re.compile(r"(\[[^\]]*\])")


def normalize(word: str) -> str:
    """minúsculas, sin acentos ni puntuación: 'Configuración,' -> 'configuracion'."""
    word = unicodedata.normalize("NFD", word.lower())
    word = "".join(c for c in word if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ]", "", word)


def vocab_word(word: str) -> str:
    """minúsculas con acentos, para la gramática de Vosk."""
    return re.sub(r"[^\wáéíóúüñ]", "", word.lower())


@dataclass
class Token:
    text: str
    kind: str  # "word" | "note" | "break"
    norm: str = ""


def parse_script(text: str) -> list[Token]:
    """Texto normal = se lee en voz alta. [texto entre corchetes] = nota, no se lee."""
    tokens: list[Token] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        for part in NOTE_RE.split(line):
            if not part:
                continue
            is_note = part.startswith("[") and part.endswith("]")
            for w in part.split():
                if is_note:
                    tokens.append(Token(w, "note"))
                else:
                    tokens.append(Token(w, "word", normalize(w)))
        tokens.append(Token("", "break"))
    while tokens and tokens[-1].kind == "break":
        tokens.pop()
    return tokens


def script_vocabulary(tokens: list[Token]) -> list[str]:
    return sorted({v for t in tokens if t.kind == "word" and (v := vocab_word(t.text))})


@lru_cache(maxsize=20000)
def similar(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) <= 3 or len(b) <= 3:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.75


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

    def update(self, heard: list[str]) -> bool:
        tail = [w for w in (normalize(h) for h in heard[-8:]) if w]
        if not tail or not self.words:
            return False
        last = tail[-1]
        lo = max(0, self.pos - self.LOOK_BACK)
        hi = min(len(self.words), self.pos + self.LOOK_AHEAD)
        best_j, best_val = None, float("-inf")
        for j in range(lo, hi):
            if not similar(last, self.words[j]):
                continue
            score = self._align(tail, j)
            dist = j - self.pos
            if -1 <= dist <= 2 and (len(last) > 2 or dist == 0):
                needed = 1
            elif 0 <= dist <= 12:
                needed = 2
            else:
                needed = 3
            if score < needed:
                continue
            val = score - abs(dist) * 0.05
            if val > best_val:
                best_j, best_val = j, val
        if best_j is None or best_j + 1 == self.pos:
            return False
        if best_j + 1 < self.pos and best_val < 3:
            return False  # no retroceder por una coincidencia débil
        self.pos = best_j + 1
        return True
