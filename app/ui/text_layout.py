"""Maquetación del guion: dónde va cada palabra (en píxeles) para un ancho y una letra dados.

Solo calcula; quien dibuja es ``PrompterWindow``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtGui import QFont, QFontMetricsF

from ..core import Token


def make_fonts(base: QFont, size: float) -> tuple[QFont, QFont]:
    """(letra del texto, letra de las notas)."""
    text = QFont(base)
    text.setPointSizeF(size)
    text.setWeight(QFont.Weight.DemiBold)
    note = QFont(text)
    note.setItalic(True)
    note.setWeight(QFont.Weight.Normal)
    note.setPointSizeF(size * 0.75)
    return text, note


@dataclass
class TextLayout:
    # posición de cada token: (x, y, ancho), o None para los saltos de línea
    positions: list[tuple[float, float, float] | None] = field(default_factory=list)
    line_height: float = 40.0
    height: float = 0.0  # alto total del texto

    @classmethod
    def build(cls, tokens: list[Token], text_font: QFont, note_font: QFont, width: float) -> "TextLayout":
        fm, nm = QFontMetricsF(text_font), QFontMetricsF(note_font)
        line_h = fm.lineSpacing() * 1.2
        space = fm.horizontalAdvance(" ")
        max_w = max(50.0, width)
        x = y = 0.0
        positions: list[tuple[float, float, float] | None] = []
        for t in tokens:
            if t.kind == "break":
                if x > 0:
                    x, y = 0.0, y + line_h
                else:
                    y += line_h * 0.5  # línea vacía: media línea de separación
                positions.append(None)
                continue
            w = (nm if t.kind == "note" else fm).horizontalAdvance(t.text)
            if x > 0 and x + w > max_w:
                x, y = 0.0, y + line_h
            positions.append((x, y, w))
            x += w + space
        return cls(positions, line_h, y + line_h)

    def token_y(self, idx: int) -> float:
        """Altura de la línea del token ``idx`` (o del siguiente visible)."""
        for p in self.positions[idx:]:
            if p is not None:
                return p[1]
        return self.height

    def first_token_from(self, y: float) -> int:
        """Primer token cuya línea empieza en ``y`` o más abajo."""
        for i, p in enumerate(self.positions):
            if p is not None and p[1] >= y:
                return i
        return len(self.positions)

    def line_tops(self) -> list[float]:
        return sorted({p[1] for p in self.positions if p is not None})
