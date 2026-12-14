"""Ventana de control: abrir/editar guion, botones, modo y ajustes, estado del micrófono.

Los controles de ajustes se enlazan con ``Settings`` en los dos sentidos (``_bind_*``):
si un ajuste cambia por un atajo o por --cmd, el control se actualiza solo.
Para añadir un ajuste al panel: una línea con ``self._slider(...)`` o ``self._checkbox(...)``.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSlider, QVBoxLayout,
    QWidget,
)

from ..actions import ACTIONS
from ..config import MODES, RANGES, Settings
from ..constants import PANEL_TITLE
from ..status import Status
from .labels import keys_text, lock_label, play_label, short_time


class Panel(QWidget):
    device_selected = Signal(object)  # índice del micrófono o None (predeterminado)
    closed = Signal()

    def __init__(self, settings: Settings, status: Status, trigger: Callable[[str], None],
                 microphones: list[tuple[int, str]]):
        super().__init__()
        self.settings, self.status, self.trigger = settings, status, trigger
        self._sync: dict[str, Callable[[], None]] = {}  # ajuste → refresca su control
        self.setWindowTitle(PANEL_TITLE)
        lay = QVBoxLayout(self)

        # guion
        lay.addLayout(self._buttons([("Abrir guion…", "open"), ("Editar guion", "edit")]))
        self.file_label = QLabel()
        self.file_label.setStyleSheet("color: gray")
        lay.addWidget(self.file_label)

        # reproducción
        row = self._buttons([("", "toggle"), ("⟲ Reiniciar", "restart"), ("▲", "up"), ("▼", "down")])
        self.play_btn = row.itemAt(0).widget()
        lay.addLayout(row)
        self.lock_btn = QPushButton()
        self.lock_btn.clicked.connect(lambda: trigger("lock"))
        lay.addWidget(self.lock_btn)
        lay.addLayout(self._buttons([("⌨ Atajos de teclado…", "shortcuts")]))
        self.shortcuts_notice = QLabel()
        self.shortcuts_notice.setWordWrap(True)
        self.shortcuts_notice.setStyleSheet("color: #d33")
        self.shortcuts_notice.hide()
        lay.addWidget(self.shortcuts_notice)

        # ajustes
        form = QFormLayout()
        form.addRow("Modo", self._mode_combo())
        form.addRow("Tamaño de letra", self._slider("font_size"))
        form.addRow("Velocidad (auto)", self._slider("speed"))
        form.addRow("Opacidad del fondo", self._slider("bg_opacity"))
        form.addRow("Línea de lectura", self._slider("reading_line"))
        form.addRow("", self._checkbox("mirror", "Espejo (para cristal de teleprompter)"))
        form.addRow("Micrófono", self._mic_combo(microphones))
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(8)
        form.addRow("Nivel", self.level)
        form.addRow("", self._checkbox("grammar", "Reconocer solo palabras del guion (más preciso)"))
        form.addRow("", self._checkbox("auto_gain", "Subir el volumen del micrófono automáticamente"))
        form.addRow("", self._checkbox("show_bar", "Botones bajo el texto (▲ ▼ escuchar, reiniciar)"))
        form.addRow("", self._checkbox("obs", "Controlar OBS (grabar, pausar y detener desde la barra)"))
        self.obs_label = QLabel()
        self.obs_label.setWordWrap(True)
        form.addRow("OBS", self.obs_label)
        lay.addLayout(form)

        # mensajes
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)
        self.heard_label = QLabel("")
        self.heard_label.setWordWrap(True)
        self.heard_label.setStyleSheet("color: #2a7")
        lay.addWidget(self.heard_label)
        lay.addWidget(self._shortcuts_help())

        settings.changed.connect(self._on_setting)
        status.changed.connect(self.refresh)
        self.refresh()

    # constructores de controles -------------------------------------------------
    def _buttons(self, spec: list[tuple[str, str]]) -> QHBoxLayout:
        row = QHBoxLayout()
        for text, action in spec:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=action: self.trigger(a))
            row.addWidget(b)
        return row

    def _slider(self, key: str) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(*RANGES[key])
        s.setValue(int(getattr(self.settings.prefs, key)))
        s.valueChanged.connect(lambda v: self.settings.set(key, v))
        self._sync[key] = lambda: self._quiet(s, s.setValue, int(getattr(self.settings.prefs, key)))
        return s

    def _checkbox(self, key: str, text: str) -> QCheckBox:
        c = QCheckBox(text)
        c.setChecked(bool(getattr(self.settings.prefs, key)))
        c.toggled.connect(lambda v: self.settings.set(key, v))
        self._sync[key] = lambda: self._quiet(c, c.setChecked, bool(getattr(self.settings.prefs, key)))
        return c

    def _mode_combo(self) -> QComboBox:
        c = QComboBox()
        for mode, text in MODES.items():
            c.addItem(text, mode)
        select = lambda: c.setCurrentIndex(max(0, c.findData(self.settings.prefs.mode)))  # noqa: E731
        select()
        c.currentIndexChanged.connect(lambda: self.settings.set("mode", c.currentData()))
        self._sync["mode"] = lambda: self._quiet(c, lambda _: select(), None)
        return c

    def _mic_combo(self, microphones: list[tuple[int, str]]) -> QComboBox:
        c = QComboBox()
        c.addItem("Predeterminado del sistema", None)
        for index, name in microphones:
            c.addItem(name, index)
        c.currentIndexChanged.connect(lambda: self.device_selected.emit(c.currentData()))
        return c

    @staticmethod
    def _quiet(widget, setter, value):
        """Cambia un control sin que vuelva a disparar su señal."""
        widget.blockSignals(True)
        setter(value)
        widget.blockSignals(False)

    def _shortcuts_help(self) -> QLabel:
        parts = [f"{keys_text(a.keys)} {a.label.lower()}" for a in ACTIONS if a.keys]
        label = QLabel("Teclas (con esta ventana, el texto o la barra activos): " + " · ".join(parts))
        label.setWordWrap(True)
        label.setStyleSheet("color: gray; font-size: 11px")
        return label

    # actualizaciones -------------------------------------------------------------
    def _on_setting(self, key: str):
        if key in self._sync:
            self._sync[key]()
        if key in ("mode", "obs"):
            self.refresh()

    def refresh(self):
        st = self.status
        self.play_btn.setText(play_label(self.settings.prefs.mode, st.playing))
        self.lock_btn.setText(lock_label(st.locked))
        if not self.settings.prefs.obs:
            self.obs_label.setText("desactivado")
        elif st.recording:
            self.obs_label.setText(("en pausa " if st.rec_paused else "grabando ") + short_time(st.rec_time))
        else:
            self.obs_label.setText(st.obs_message or "buscando…")
        self.obs_label.setStyleSheet("color: #d33" if st.recording and not st.rec_paused else "")

    def show_file(self, text: str):
        self.file_label.setText(text)

    def show_status(self, text: str):
        self.status_label.setText(text)

    def show_level(self, level: float):
        self.level.setValue(int(level * 100))

    def show_shortcut_problems(self, text: str):
        self.shortcuts_notice.setText(text)
        self.shortcuts_notice.setVisible(bool(text))

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_heard(self, words: list[str]):
        self.heard_label.setText("Oído: " + " ".join(words))

    def closeEvent(self, e):
        self.closed.emit()
