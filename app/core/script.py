"""El guion: texto → tokens que se muestran y se siguen con la voz.

Formato:
    Texto normal          → se lee en voz alta (tokens "word").
    [entre corchetes]     → nota: se ve, pero no se lee (tokens "note").
    Salto de línea        → token "break".

Para añadir un tipo nuevo de elemento (por ejemplo acciones como ``[[slide: siguiente]]``),
el sitio es ``parse_script``: genera un token con su propio ``kind`` y haz que la vista
y la app lo traten.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

NOTE_RE = re.compile(r"(\[[^\]]*\])")


def normalize(word: str) -> str:
    """Minúsculas, sin acentos ni puntuación: 'Configuración,' → 'configuracion'."""
    word = unicodedata.normalize("NFD", word.lower())
    word = "".join(c for c in word if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ]", "", word)


def vocab_word(word: str) -> str:
    """Minúsculas con acentos, para la gramática de Vosk."""
    return re.sub(r"[^\wáéíóúüñ]", "", word.lower())


@dataclass
class Token:
    text: str
    kind: str  # "word" | "note" | "break"
    norm: str = ""


def parse_script(text: str) -> list[Token]:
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
    """Palabras distintas del guion (para restringir lo que reconoce Vosk)."""
    return sorted({v for t in tokens if t.kind == "word" and (v := vocab_word(t.text))})
