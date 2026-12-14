"""El cuadro del texto: ventana transparente, siempre encima, que deja pasar el ratón.

Sabe dibujar el guion y desplazarlo suavemente. No decide *a dónde* ir: eso lo pide la app
(``scroll_to_token``, ``step_line``…). Avisa con señales cuando el usuario la mueve o
desplaza el texto con la rueda.
"""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..config import Settings
from ..constants import OVERLAY_TITLE
from ..core import Token
from ..desktop.capture import exclude_from_capture
from .text_layout import TextLayout, make_fonts

ACCENT = QColor(255, 200, 40)
COLOR_TEXT = QColor(255, 255, 255)
COLOR_READ = QColor(150, 150, 150, 170)  # palabras ya leídas
COLOR_CURRENT = QColor(255, 215, 50)  # la siguiente palabra que toca decir
COLOR_NOTE = QColor(110, 190, 255)
COLOR_SHADOW = QColor(0, 0, 0, 230)


class PrompterWindow(QWidget):
    MARGIN = 28
    FRAME_MS = 16  # ~60 fps
    SMOOTHING = 7.0  # rapidez con que el scroll alcanza su objetivo

    geometry_changed = Signal()
    user_scrolled = Signal(int)  # con la rueda; token que quedó en la línea de lectura

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.setWindowTitle(OVERLAY_TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.locked = True
        self._apply_flags()

        self.tokens: list[Token] = []
        self.text_layout = TextLayout()
        self.current_token = -1  # resaltado (-1: ninguno)
        self.scroll = 0.0  # desplazamiento actual (px)
        self.target = 0.0  # desplazamiento al que se va
        self.auto_speed = 0.0  # px/s en modo automático (0: quieto)
        self._follow_token: int | None = None  # token a mantener en la línea al cambiar la letra

        settings.changed.connect(self._on_setting)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(self.FRAME_MS)

    # ventana ----------------------------------------------------------------
    def _apply_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if self.locked:
            flags |= Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)

    def set_locked(self, locked: bool):
        """Fijado: el ratón lo atraviesa. Desbloqueado: se puede mover y redimensionar."""
        geo = self.geometry()
        self.locked = locked
        self._apply_flags()  # cambiar los flags oculta la ventana
        self.setGeometry(geo)
        self.show()
        if not locked:
            self.activateWindow()

    def showEvent(self, e):
        exclude_from_capture(self)

    def moveEvent(self, e):
        self.geometry_changed.emit()

    def resizeEvent(self, e):
        self.relayout()
        self.geometry_changed.emit()

    def _on_setting(self, key: str):
        if key == "font_size":
            self.relayout()
        else:
            self.update()

    # contenido ----------------------------------------------------------------
    def set_tokens(self, tokens: list[Token]):
        self.tokens = tokens
        self.current_token = -1
        self._follow_token = None
        self.scroll = self.target = 0.0
        self.relayout()

    def fonts(self) -> tuple[QFont, QFont]:
        return make_fonts(self.font(), self.settings.prefs.font_size)

    def relayout(self):
        text_font, note_font = self.fonts()
        self.text_layout = TextLayout.build(self.tokens, text_font, note_font, self.width() - 2 * self.MARGIN)
        if self._follow_token is not None:
            self.target = self.text_layout.token_y(self._follow_token)
        self.update()

    def set_current_token(self, idx: int):
        self.current_token = idx
        self.update()

    # desplazamiento -------------------------------------------------------------
    def scroll_to_token(self, idx: int):
        """Lleva la línea del token ``idx`` a la línea de lectura (y la mantiene ahí)."""
        self._follow_token = idx
        self.target = self.text_layout.token_y(idx)

    def scroll_to_top(self):
        self._follow_token = None
        self.target = 0.0

    def step_line(self, delta: int) -> int:
        """Sube (-1) o baja (+1) una línea. Devuelve el primer token de la nueva línea."""
        tops = self.text_layout.line_tops()
        if not tops:
            return 0
        cur = self.target
        if delta > 0:
            self.target = next((t for t in tops if t > cur + 1), tops[-1])
        else:
            self.target = next((t for t in reversed(tops) if t < cur - 1), 0.0)
        self._follow_token = None
        return self.text_layout.first_token_from(self.target - 1)

    def token_at_reading_line(self) -> int:
        return self.text_layout.first_token_from(self.scroll - self.text_layout.line_height * 0.5)

    def _tick(self):
        dt = min(0.1, self._clock.restart() / 1000)
        if self.auto_speed:
            self._follow_token = None
            self.target = min(self.text_layout.height, self.target + self.auto_speed * dt)
        diff = self.target - self.scroll
        if abs(diff) > 0.3:
            self.scroll += diff * min(1.0, dt * self.SMOOTHING)
            self.update()
        elif diff:
            self.scroll = self.target
            self.update()

    # pintura --------------------------------------------------------------------
    def paintEvent(self, e):
        prefs = self.settings.prefs
        lay = self.text_layout
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, int(prefs.bg_opacity * 2.55)))
        p.drawRoundedRect(frame, 14, 14)

        read_y = self.height() * prefs.reading_line / 100
        self._paint_reading_marker(p, read_y + lay.line_height * 0.45)

        p.save()
        if prefs.mirror:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        self._paint_text(p, offset=read_y - self.scroll)
        p.restore()

        if not self.locked:
            self._paint_unlocked_hint(p, frame)
        p.end()

    def _paint_reading_marker(self, p: QPainter, cy: float):
        p.setBrush(QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 200))
        p.drawPolygon(QPolygonF([QPointF(6, cy - 9), QPointF(18, cy), QPointF(6, cy + 9)]))

    def _paint_text(self, p: QPainter, offset: float):
        text_font, note_font = self.fonts()
        asc_text = QFontMetricsF(text_font).ascent()
        line_h = self.text_layout.line_height
        cur = self.current_token
        for i, t in enumerate(self.tokens):
            pos = self.text_layout.positions[i] if i < len(self.text_layout.positions) else None
            if pos is None:
                continue
            y = pos[1] + offset
            if y < -line_h or y > self.height():
                continue
            if t.kind == "note":
                p.setFont(note_font)
                color, base = COLOR_NOTE, y + asc_text  # alineada con la línea del texto
            else:
                p.setFont(text_font)
                base = y + asc_text
                color = COLOR_READ if 0 <= i < cur else COLOR_CURRENT if i == cur else COLOR_TEXT
            x = self.MARGIN + pos[0]
            p.setPen(COLOR_SHADOW)
            for dx, dy in ((2, 2), (-1, -1), (2, -1), (-1, 2)):
                p.drawText(QPointF(x + dx, base + dy), t.text)
            p.setPen(color)
            p.drawText(QPointF(x, base), t.text)

    def _paint_unlocked_hint(self, p: QPainter, frame: QRectF):
        p.setPen(QPen(ACCENT, 2, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(frame, 14, 14)
        w, h = self.width(), self.height()
        p.setBrush(ACCENT)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(w - 4, h - 26), QPointF(w - 4, h - 4), QPointF(w - 26, h - 4)]))
        p.setPen(ACCENT)
        p.setFont(QFont(self.font().family(), 10))
        p.drawText(QPointF(12, h - 10),
                   "Arrastra para mover · esquina para cambiar tamaño · rueda para desplazar · L para fijar")

    # ratón (solo cuando está desbloqueado) ---------------------------------------
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pt = e.position()
        handle = self.windowHandle()
        if pt.x() > self.width() - 30 and pt.y() > self.height() - 30:
            handle.startSystemResize(Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
        else:
            handle.startSystemMove()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        lay = self.text_layout
        self.target = max(0.0, min(lay.height, self.target - steps * lay.line_height))
        self._follow_token = None
        self.user_scrolled.emit(lay.first_token_from(self.target - 1))
