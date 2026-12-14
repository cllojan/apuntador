"""El guion abierto: texto, archivo de origen y tokens ya analizados."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .script import Token, parse_script, script_vocabulary


@dataclass
class ScriptDocument:
    text: str
    path: Path | None = None
    tokens: list[Token] = field(init=False)

    def __post_init__(self):
        self.tokens = parse_script(self.text)

    @classmethod
    def from_file(cls, path: Path) -> "ScriptDocument":
        return cls(path.read_text(encoding="utf-8"), path)

    def save(self, text: str, path: Path | None = None) -> "ScriptDocument":
        """Guarda el texto (en ``path`` o en el archivo actual) y devuelve el documento nuevo."""
        target = path or self.path
        if target is None:
            raise ValueError("el guion no tiene archivo")
        target.write_text(text, encoding="utf-8")
        return ScriptDocument(text, target)

    @property
    def vocabulary(self) -> list[str]:
        return script_vocabulary(self.tokens)

    @property
    def label(self) -> str:
        return str(self.path) if self.path else "(guion sin guardar)"
