"""Barra de botones pegada bajo el cuadro del texto.

Es otra ventana porque el cuadro deja pasar el ratón (click-through) y no podría recibir
clics. Con el script de KWin activo recibe el foco al pasar el ratón (para las flechas);
si no, no toma nunca el foco, para no quitárselo a Canva, VS Code…
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ..config import Settings
from ..constants import BAR_TITLE
from ..desktop.capture import exclude_from_capture
from ..status import Status
from .labels import play_label, short_time
from .prompter import PrompterWindow

STYLE = """
    QPushButton { background: rgba(255,255,255,30); color: white; font-size: 15px;
                  border: 1px solid rgba(255,255,255,70); border-radius: 8px; padding: 5px 14px; }
    QPushButton:hover { background: rgba(255,200,40,90); }
    QPushButton:pressed { background: rgba(255,200,40,170); }
    QPushButton#record { background: rgba(220,40,40,150); }
    QPushButton#record:hover { background: rgba(240,60,60,210); }
    QLabel#rec_time { color: #ff5050; font-size: 15px; font-weight: bold; padding: 0 4px; }
    QLabel#rec_time[paused="true"] { color: #ffc828; }
"""

# (texto, acción, ayuda). "toggle" cambia de texto según el estado.
BUTTONS = [
    ("▲ Atrás", "up", "Retroceder una línea"),
    ("▼ Adelante", "down", "Avanzar una línea"),
    ("", "toggle", "Empezar / dejar de escuchar"),
    ("⟲", "restart", "Volver al principio"),
]

# Botones de OBS: solo se ven con OBS conectado (ver refresh)
OBS_BUTTONS = [
    ("⏺ Grabar", "record", "Empezar a grabar en OBS"),
    ("", "record_pause", "Pausar / reanudar la grabación"),
    ("⏹ Detener", "record_stop", "Detener la grabación"),
]


class ControlBar(QWidget):
    GAP = 4  # separación con el cuadro del texto

    def __init__(self, settings: Settings, status: Status, prompter: PrompterWindow,
                 trigger: Callable[[str], None], focusable: bool):
        super().__init__()
        self.settings, self.status, self.prompter = settings, status, prompter
        self.setWindowTitle(BAR_TITLE)
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if not focusable:
            flags |= Qt.WindowType.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.addStretch()
        self.buttons: dict[str, QPushButton] = {}
        self._add_buttons(lay, BUTTONS, trigger)
        lay.addSpacing(14)
        self.rec_time = QLabel()
        self.rec_time.setObjectName("rec_time")
        lay.addWidget(self.rec_time)
        self._add_buttons(lay, OBS_BUTTONS, trigger)
        self.buttons["record"].setObjectName("record")
        lay.addStretch()

        prompter.geometry_changed.connect(self.reposition)
        status.changed.connect(self.refresh)
        settings.changed.connect(self._on_setting)
        self.refresh()

    def _add_buttons(self, lay: QHBoxLayout, spec, trigger: Callable[[str], None]):
        for text, action, tip in spec:
            b = QPushButton(text)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, a=action: trigger(a))
            lay.addWidget(b)
            self.buttons[action] = b

    def _on_setting(self, key: str):
        if key == "mode":
            self.refresh()
        elif key == "bg_opacity":
            self.update()

    def refresh(self):
        st = self.status
        self.buttons["toggle"].setText(play_label(self.settings.prefs.mode, st.playing, short=True))
        # OBS: [⏺ Grabar] sin grabar; [● 01:23] [⏸ Pausar] [⏹ Detener] grabando
        visible = {
            self.buttons["record"]: st.obs_connected and not st.recording,
            self.buttons["record_pause"]: st.recording,
            self.buttons["record_stop"]: st.recording,
            self.rec_time: st.recording,
        }
        self.buttons["record_pause"].setText("⏵ Reanudar" if st.rec_paused else "⏸ Pausar")
        self.rec_time.setText(("❚❚ " if st.rec_paused else "● ") + short_time(st.rec_time))
        if self.rec_time.property("paused") != st.rec_paused:
            self.rec_time.setProperty("paused", st.rec_paused)
            self.rec_time.style().polish(self.rec_time)  # aplicar el color del estado
        if any(w.isHidden() == v for w, v in visible.items()):
            for w, v in visible.items():
                w.setVisible(v)
            self.reposition()

    def showEvent(self, e):
        self.reposition()
        exclude_from_capture(self)

    def reposition(self):
        """Justo debajo del cuadro y con su mismo ancho (más ancha si los botones no caben,
        centrada); encima del cuadro si no cabe en la pantalla."""
        if not self.isVisible():
            return
        g = self.prompter.frameGeometry()
        width = max(g.width(), self.layout().minimumSize().width())
        self.setFixedWidth(width)
        self.adjustSize()
        y = g.bottom() + 1 + self.GAP
        screen = self.prompter.screen().availableGeometry()
        if y + self.height() > screen.bottom():
            y = g.top() - self.GAP - self.height()
        self.move(g.center().x() - width // 2, y)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, max(90, int(self.settings.prefs.bg_opacity * 2.55))))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        p.end()
