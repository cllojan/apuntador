#!/usr/bin/env python3
"""Teleprompter transparente que sigue tu voz.

Uso:
    python teleprompter.py [guion.txt]
    python teleprompter.py --cmd toggle     # controla la app ya abierta (para atajos del sistema)
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_NAME = "vosk-model-small-es-0.42"
SERVER_NAME = "teleapp-teleprompter"
COMMANDS = ["toggle", "restart", "up", "down", "lock", "faster", "slower", "bigger", "smaller", "quit"]


def parse_args():
    ap = argparse.ArgumentParser(description="Teleprompter transparente con seguimiento de voz")
    ap.add_argument("script", nargs="?", help="archivo de texto con el guion")
    ap.add_argument("--model", help="carpeta de un modelo Vosk (por defecto se descarga el pequeño en español)")
    ap.add_argument("--wayland", action="store_true", help="usar Wayland nativo en vez de XWayland (no se mantiene encima)")
    ap.add_argument("--cmd", choices=COMMANDS, help="enviar una orden a la app ya abierta y salir")
    return ap.parse_args()


ARGS = parse_args()

# En Wayland las apps no pueden ponerse "siempre encima" ni ser click-through de forma fiable.
# Por XWayland (xcb) sí, y funciona en KDE, GNOME, Hyprland, etc.
if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY") and not ARGS.wayland:
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, QSettings, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QKeySequence, QPainter, QPen, QPolygonF, QShortcut  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QPlainTextEdit, QProgressBar, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from tracker import Tracker, parse_script, script_vocabulary  # noqa: E402

SAMPLE = """[Este es un guion de ejemplo. Lo que va entre corchetes es una nota: se ve, pero no hace falta leerlo.]
Hola a todos. En este video les voy a presentar nuestra parte del proyecto.
Primero veremos las diapositivas y después pasaremos al código.

[Cambia a la siguiente diapositiva]
Como pueden ver aquí, el sistema tiene tres partes principales.
La primera se encarga de recibir los datos, la segunda los procesa y la tercera muestra los resultados.

[Abre Visual Studio Code]
Ahora vamos al código. Esta función es la que valida los datos de entrada.
Si los datos son correctos, continúa con el proceso. Si no, muestra un mensaje de error.

Y eso es todo de mi parte. Muchas gracias.
"""


# --------------------------------------------------------------------------- voz
class VoiceEngine(QObject):
    status = Signal(str)
    level = Signal(float)
    heard = Signal(str, bool)  # texto, es_final

    def __init__(self, model_path: str | None):
        super().__init__()
        self.model_path = model_path
        self.listening = False
        self.device = None
        self.use_grammar = True
        self.vocab: list[str] = []
        self._rebuild = threading.Event()
        self._reopen = threading.Event()
        self._stop = threading.Event()
        self._q: queue.Queue[bytes] = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def set_vocab(self, vocab: list[str]):
        self.vocab = vocab
        self._rebuild.set()

    def set_grammar(self, on: bool):
        self.use_grammar = on
        self._rebuild.set()

    def set_device(self, device):
        self.device = device
        self._reopen.set()

    def reset(self):
        self._rebuild.set()

    def _audio_cb(self, data, frames, time_info, status):
        buf = bytes(data)
        self._q.put(buf)
        samples = array("h", buf)
        peak = max((abs(s) for s in samples[::8]), default=0)
        self.level.emit(min(1.0, peak / 20000))

    def _run(self):
        try:
            import sounddevice as sd
            import vosk
        except Exception as e:  # noqa: BLE001
            self.status.emit(f"Sin voz: falta una dependencia ({e})")
            return
        vosk.SetLogLevel(-1)
        self.status.emit("Cargando modelo de voz… (la primera vez se descarga, ~40 MB)")
        try:
            model = vosk.Model(self.model_path) if self.model_path else vosk.Model(model_name=MODEL_NAME)
        except Exception as e:  # noqa: BLE001
            self.status.emit(f"No se pudo cargar el modelo de voz: {e}")
            return

        while not self._stop.is_set():
            self._reopen.clear()
            try:
                info = sd.query_devices(self.device, "input")
                rate = int(info["default_samplerate"])
                stream = sd.RawInputStream(samplerate=rate, blocksize=int(rate * 0.1), device=self.device,
                                           dtype="int16", channels=1, callback=self._audio_cb)
            except Exception as e:  # noqa: BLE001
                self.status.emit(f"Error con el micrófono: {e}")
                self._reopen.wait(2)
                continue
            self.status.emit(f"Micrófono listo: {info['name']}")
            rec = None
            last_partial = ""
            with stream:
                while not self._stop.is_set() and not self._reopen.is_set():
                    try:
                        data = self._q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if not self.listening:
                        rec = None
                        continue
                    if rec is None or self._rebuild.is_set():
                        self._rebuild.clear()
                        if self.use_grammar and self.vocab:
                            rec = vosk.KaldiRecognizer(model, rate, json.dumps(self.vocab + ["[unk]"], ensure_ascii=False))
                        else:
                            rec = vosk.KaldiRecognizer(model, rate)
                        last_partial = ""
                    if rec.AcceptWaveform(data):
                        text = json.loads(rec.Result()).get("text", "")
                        last_partial = ""
                        if text:
                            self.heard.emit(text, True)
                    else:
                        text = json.loads(rec.PartialResult()).get("partial", "")
                        if text and text != last_partial:
                            last_partial = text
                            self.heard.emit(text, False)
            while not self._q.empty():
                self._q.get_nowait()


# --------------------------------------------------------------------- overlay
class Prompter(QWidget):
    MARGIN = 28

    def __init__(self, ctl: "Controller"):
        super().__init__()
        self.ctl = ctl
        self.setWindowTitle("Teleprompter")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.locked = True
        self._apply_flags()
        self.positions: list[tuple[float, float, float] | None] = []
        self.content_h = 0.0
        self.line_h = 40.0
        self.scroll = 0.0
        self.target = 0.0

    # ventana ----------------------------------------------------------------
    def _apply_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if self.locked:
            flags |= Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)

    def set_locked(self, locked: bool):
        geo = self.geometry()
        self.locked = locked
        self._apply_flags()
        self.setGeometry(geo)
        self.show()
        self.exclude_from_capture()

    def exclude_from_capture(self):
        """Windows: la ventana no sale en grabaciones ni al compartir pantalla."""
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)
            except Exception:  # noqa: BLE001
                pass

    # layout -----------------------------------------------------------------
    def fonts(self):
        f = QFont(self.font())
        f.setPointSizeF(self.ctl.cfg["font_size"])
        f.setWeight(QFont.Weight.DemiBold)
        n = QFont(f)
        n.setItalic(True)
        n.setWeight(QFont.Weight.Normal)
        n.setPointSizeF(f.pointSizeF() * 0.75)
        return f, n

    def relayout(self):
        f, n = self.fonts()
        fm, nm = QFontMetricsF(f), QFontMetricsF(n)
        self.line_h = fm.lineSpacing() * 1.2
        space = fm.horizontalAdvance(" ")
        maxw = max(50.0, self.width() - 2 * self.MARGIN)
        x = y = 0.0
        self.positions = []
        for t in self.ctl.tokens:
            if t.kind == "break":
                if x > 0:
                    x, y = 0.0, y + self.line_h
                else:
                    y += self.line_h * 0.5
                self.positions.append(None)
                continue
            w = (nm if t.kind == "note" else fm).horizontalAdvance(t.text)
            if x > 0 and x + w > maxw:
                x, y = 0.0, y + self.line_h
            self.positions.append((x, y, w))
            x += w + space
        self.content_h = y + self.line_h
        self.ctl.refresh_target()
        self.update()

    def token_y(self, idx: int) -> float:
        if idx >= len(self.positions):
            return self.content_h
        for p in self.positions[idx:]:
            if p is not None:
                return p[1]
        return self.content_h

    def token_at_reading_line(self) -> int:
        for i, p in enumerate(self.positions):
            if p is not None and p[1] >= self.scroll - self.line_h * 0.5:
                return i
        return len(self.positions)

    def line_tops(self) -> list[float]:
        return sorted({p[1] for p in self.positions if p is not None})

    def resizeEvent(self, e):
        self.relayout()

    # pintura ----------------------------------------------------------------
    def paintEvent(self, e):
        cfg = self.ctl.cfg
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, int(cfg["bg_opacity"] * 2.55)))
        p.drawRoundedRect(r, 14, 14)

        read_y = self.height() * cfg["reading_line"] / 100
        # marcador de línea de lectura
        p.setBrush(QColor(255, 200, 40, 200))
        cy = read_y + self.line_h * 0.45
        p.drawPolygon(QPolygonF([QPointF(6, cy - 9), QPointF(18, cy), QPointF(6, cy + 9)]))

        p.save()
        if cfg["mirror"]:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        f, n = self.fonts()
        asc_f, asc_n = QFontMetricsF(f).ascent(), QFontMetricsF(n).ascent()
        off = read_y - self.scroll
        cur = self.ctl.tracker.current_token if self.ctl.cfg["mode"] == "voz" else -1
        shadow = QColor(0, 0, 0, 230)
        for i, t in enumerate(self.ctl.tokens):
            pos = self.positions[i] if i < len(self.positions) else None
            if pos is None:
                continue
            y = pos[1] + off
            if y < -self.line_h or y > self.height():
                continue
            if t.kind == "note":
                p.setFont(n)
                color, base = QColor(110, 190, 255), y + asc_n + (asc_f - asc_n)
            else:
                p.setFont(f)
                base = y + asc_f
                if cur >= 0 and i < cur:
                    color = QColor(150, 150, 150, 170)
                elif i == cur:
                    color = QColor(255, 215, 50)
                else:
                    color = QColor(255, 255, 255)
            x = self.MARGIN + pos[0]
            p.setPen(shadow)
            for dx, dy in ((2, 2), (-1, -1), (2, -1), (-1, 2)):
                p.drawText(QPointF(x + dx, base + dy), t.text)
            p.setPen(color)
            p.drawText(QPointF(x, base), t.text)
        p.restore()

        if not self.locked:
            p.setPen(QPen(QColor(255, 200, 40), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 14, 14)
            p.setBrush(QColor(255, 200, 40))
            p.setPen(Qt.PenStyle.NoPen)
            w, h = self.width(), self.height()
            p.drawPolygon(QPolygonF([QPointF(w - 4, h - 26), QPointF(w - 4, h - 4), QPointF(w - 26, h - 4)]))
            p.setPen(QColor(255, 200, 40))
            p.setFont(QFont(self.font().family(), 10))
            p.drawText(QPointF(12, h - 10), "Arrastra para mover · esquina para cambiar tamaño · rueda para desplazar · L para fijar")
        p.end()

    # ratón (solo cuando está desbloqueado) -----------------------------------
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pt = e.position()
        h = self.windowHandle()
        if pt.x() > self.width() - 30 and pt.y() > self.height() - 30:
            h.startSystemResize(Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
        else:
            h.startSystemMove()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        self.target = max(0.0, min(self.content_h, self.target - steps * self.line_h))
        self.ctl.after_manual_scroll()


# ------------------------------------------------------------------ editor
class ScriptEditor(QDialog):
    def __init__(self, parent, text: str):
        super().__init__(parent)
        self.setWindowTitle("Editar guion")
        self.resize(700, 600)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Escribe o pega tu guion. Lo que pongas [entre corchetes] es una nota que no se lee."))
        self.edit = QPlainTextEdit(text)
        f = self.edit.font()
        f.setPointSize(12)
        self.edit.setFont(f)
        lay.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# ------------------------------------------------------------------ panel
class Panel(QWidget):
    def __init__(self, ctl: "Controller"):
        super().__init__()
        self.ctl = ctl
        cfg = ctl.cfg
        self.setWindowTitle("Teleprompter · control")
        lay = QVBoxLayout(self)

        row = QHBoxLayout()
        b_open = QPushButton("Abrir guion…")
        b_open.clicked.connect(ctl.open_dialog)
        b_edit = QPushButton("Editar guion")
        b_edit.clicked.connect(ctl.edit_script)
        row.addWidget(b_open)
        row.addWidget(b_edit)
        lay.addLayout(row)
        self.file_lbl = QLabel()
        self.file_lbl.setStyleSheet("color: gray")
        lay.addWidget(self.file_lbl)

        row = QHBoxLayout()
        self.play_btn = QPushButton()
        self.play_btn.clicked.connect(ctl.toggle)
        b_restart = QPushButton("⟲ Reiniciar")
        b_restart.clicked.connect(ctl.restart)
        b_up = QPushButton("▲")
        b_up.clicked.connect(lambda: ctl.move_line(-1))
        b_down = QPushButton("▼")
        b_down.clicked.connect(lambda: ctl.move_line(1))
        for b in (self.play_btn, b_restart, b_up, b_down):
            row.addWidget(b)
        lay.addLayout(row)
        self.lock_btn = QPushButton()
        self.lock_btn.clicked.connect(ctl.toggle_lock)
        lay.addWidget(self.lock_btn)

        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItem("Voz (sigue lo que dices)", "voz")
        self.mode.addItem("Automático (velocidad fija)", "auto")
        self.mode.addItem("Manual", "manual")
        self.mode.setCurrentIndex(max(0, self.mode.findData(cfg["mode"])))
        self.mode.currentIndexChanged.connect(lambda: ctl.set_mode(self.mode.currentData()))
        form.addRow("Modo", self.mode)

        def slider(key, lo, hi, cb=None):
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(lo, hi)
            s.setValue(int(cfg[key]))
            s.valueChanged.connect(lambda v: ctl.set_cfg(key, v, cb))
            return s

        self.font_s = slider("font_size", 14, 110, "relayout")
        form.addRow("Tamaño de letra", self.font_s)
        self.speed_s = slider("speed", 5, 300)
        form.addRow("Velocidad (auto)", self.speed_s)
        form.addRow("Opacidad del fondo", slider("bg_opacity", 0, 100))
        form.addRow("Línea de lectura", slider("reading_line", 10, 70, "target"))
        mirror = QCheckBox("Espejo (para cristal de teleprompter)")
        mirror.setChecked(cfg["mirror"])
        mirror.toggled.connect(lambda v: ctl.set_cfg("mirror", v))
        form.addRow("", mirror)

        self.mic = QComboBox()
        self.mic.addItem("Predeterminado del sistema", None)
        try:
            import sounddevice as sd
            for i, d in enumerate(sd.query_devices()):
                if d["max_input_channels"] > 0:
                    self.mic.addItem(d["name"], i)
        except Exception:  # noqa: BLE001
            pass
        self.mic.currentIndexChanged.connect(lambda: ctl.voice.set_device(self.mic.currentData()))
        form.addRow("Micrófono", self.mic)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(8)
        form.addRow("Nivel", self.level)
        grammar = QCheckBox("Reconocer solo palabras del guion (más preciso)")
        grammar.setChecked(cfg["grammar"])
        grammar.toggled.connect(lambda v: (ctl.set_cfg("grammar", v), ctl.voice.set_grammar(v)))
        form.addRow("", grammar)
        lay.addLayout(form)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.heard = QLabel("")
        self.heard.setWordWrap(True)
        self.heard.setStyleSheet("color: #2a7")
        lay.addWidget(self.heard)
        help_ = QLabel("Atajos (con esta ventana activa): Espacio iniciar/pausar · Inicio reiniciar · "
                       "↑/↓ línea · L fijar/mover · +/- velocidad · Ctrl +/- letra")
        help_.setWordWrap(True)
        help_.setStyleSheet("color: gray; font-size: 11px")
        lay.addWidget(help_)

        keys = {
            "Space": ctl.toggle, "Home": ctl.restart, "Up": lambda: ctl.move_line(-1),
            "Down": lambda: ctl.move_line(1), "L": ctl.toggle_lock, "+": lambda: ctl.nudge_speed(10),
            "=": lambda: ctl.nudge_speed(10), "-": lambda: ctl.nudge_speed(-10),
            "Ctrl++": lambda: ctl.nudge_font(4), "Ctrl+=": lambda: ctl.nudge_font(4),
            "Ctrl+-": lambda: ctl.nudge_font(-4), "Ctrl+O": ctl.open_dialog,
        }
        for k, fn in keys.items():
            for win in (self, ctl.prompter):  # solo en estas ventanas (no en el editor)
                QShortcut(QKeySequence(k), win).activated.connect(fn)

    def closeEvent(self, e):
        self.ctl.quit()


# ------------------------------------------------------------------ control
DEFAULTS = {"font_size": 40, "speed": 60, "bg_opacity": 45, "reading_line": 30, "mirror": False,
            "mode": "voz", "grammar": True}


class Controller(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.settings = QSettings("teleapp", "teleprompter")
        self.cfg = {}
        for k, v in DEFAULTS.items():
            val = self.settings.value(k, v)
            if isinstance(v, bool):
                val = val in (True, "true", "1", 1)
            elif isinstance(v, (int, float)):
                val = type(v)(val)
            self.cfg[k] = val
        self.playing = False
        self.script_path: Path | None = None
        self.tokens = parse_script("")
        self.tracker = Tracker(self.tokens)
        self.context: list[str] = []

        self.voice = VoiceEngine(ARGS.model)
        self.voice.use_grammar = self.cfg["grammar"]
        self.prompter = Prompter(self)
        self.panel = Panel(self)
        self.voice.status.connect(self.panel.status.setText)
        self.voice.level.connect(lambda v: self.panel.level.setValue(int(v * 100)))
        self.voice.heard.connect(self.on_heard)

        geo = self.settings.value("geometry")
        if geo:
            self.prompter.restoreGeometry(geo)
        else:
            scr = app.primaryScreen().availableGeometry()
            self.prompter.setGeometry(scr.x() + scr.width() // 2 - 450, scr.y() + 20, 900, 320)

        path = ARGS.script or self.settings.value("script_path")
        if path and Path(path).is_file():
            self.load_file(Path(path))
        elif (HERE / "guion.txt").is_file():
            self.load_file(HERE / "guion.txt")
        else:
            self.load_text(SAMPLE)

        self.prompter.show()
        self.prompter.exclude_from_capture()
        self.panel.resize(420, 560)
        self.panel.show()
        self.update_buttons()
        self.voice.start()

        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

        self.server = QLocalServer(self)
        QLocalServer.removeServer(SERVER_NAME)
        self.server.listen(SERVER_NAME)
        self.server.newConnection.connect(self.on_command)

    # guion ------------------------------------------------------------------
    def load_text(self, text: str):
        self.tokens = parse_script(text)
        self.tracker = Tracker(self.tokens)
        self.context = []
        self.voice.set_vocab(script_vocabulary(self.tokens))
        self.prompter.scroll = self.prompter.target = 0
        self.prompter.relayout()
        self.panel.file_lbl.setText(str(self.script_path) if self.script_path else "(guion sin guardar)")

    def load_file(self, path: Path):
        self.script_path = path
        self.settings.setValue("script_path", str(path))
        self.load_text(path.read_text(encoding="utf-8"))

    def open_dialog(self):
        fn, _ = QFileDialog.getOpenFileName(self.panel, "Abrir guion", str(HERE), "Texto (*.txt *.md);;Todos (*)")
        if fn:
            self.load_file(Path(fn))

    def edit_script(self):
        text = self.script_path.read_text(encoding="utf-8") if self.script_path else SAMPLE
        dlg = ScriptEditor(self.panel, text)
        if dlg.exec():
            if not self.script_path:
                fn, _ = QFileDialog.getSaveFileName(self.panel, "Guardar guion", str(HERE / "guion.txt"), "Texto (*.txt)")
                if not fn:
                    return
                self.script_path = Path(fn)
            self.script_path.write_text(dlg.edit.toPlainText(), encoding="utf-8")
            self.load_file(self.script_path)

    # estado -----------------------------------------------------------------
    def set_cfg(self, key, value, after=None):
        self.cfg[key] = value
        self.settings.setValue(key, value)
        if after == "relayout":
            self.prompter.relayout()
        elif after == "target":
            self.refresh_target()
        self.prompter.update()

    def set_mode(self, mode):
        self.set_cfg("mode", mode)
        if mode == "voz":
            self.tracker.set_token(self.prompter.token_at_reading_line())
            self.refresh_target()
        self.voice.listening = self.playing and mode == "voz"
        self.update_buttons()

    def refresh_target(self):
        if self.cfg["mode"] == "voz":
            self.prompter.target = self.prompter.token_y(self.tracker.current_token)

    def toggle(self):
        self.playing = not self.playing
        self.voice.listening = self.playing and self.cfg["mode"] == "voz"
        if self.playing:
            self.voice.reset()
            self.context = []
        self.update_buttons()

    def restart(self):
        self.tracker.pos = 0
        self.context = []
        self.voice.reset()
        self.prompter.target = 0
        self.prompter.update()

    def move_line(self, delta: int):
        tops = self.prompter.line_tops()
        if not tops:
            return
        cur = self.prompter.target
        if delta > 0:
            nxt = next((t for t in tops if t > cur + 1), tops[-1])
        else:
            nxt = next((t for t in reversed(tops) if t < cur - 1), 0.0)
        self.prompter.target = nxt
        self.after_manual_scroll()

    def after_manual_scroll(self):
        if self.cfg["mode"] == "voz":
            for i, p in enumerate(self.prompter.positions):
                if p is not None and p[1] >= self.prompter.target - 1:
                    self.tracker.set_token(i)
                    break
            self.context = []
            self.voice.reset()
            self.refresh_target()
        self.prompter.update()

    def toggle_lock(self):
        self.prompter.set_locked(not self.prompter.locked)
        if not self.prompter.locked:
            self.prompter.activateWindow()
        self.update_buttons()

    def nudge_speed(self, d):
        self.panel.speed_s.setValue(self.panel.speed_s.value() + d)

    def nudge_font(self, d):
        self.panel.font_s.setValue(self.panel.font_s.value() + d)

    def update_buttons(self):
        if self.cfg["mode"] == "voz":
            self.panel.play_btn.setText("⏸ Dejar de escuchar" if self.playing else "🎤 Empezar a escuchar")
        else:
            self.panel.play_btn.setText("⏸ Pausar" if self.playing else "▶ Iniciar")
        self.panel.lock_btn.setText("🔓 Mover / redimensionar el texto" if self.prompter.locked
                                    else "🔒 Fijar (el ratón lo atraviesa)")

    # voz --------------------------------------------------------------------
    def on_heard(self, text: str, final: bool):
        words = [w for w in text.split() if w != "[unk]"]
        seq = self.context + words
        if final:
            self.context = seq[-6:]
        self.panel.heard.setText("Oído: " + " ".join(seq[-10:]))
        if self.cfg["mode"] == "voz" and self.tracker.update(seq):
            self.refresh_target()
            self.prompter.update()

    # animación --------------------------------------------------------------
    def tick(self):
        dt = min(0.1, self.clock.restart() / 1000)
        pr = self.prompter
        if self.cfg["mode"] == "auto" and self.playing:
            pr.target = min(pr.content_h, pr.target + self.cfg["speed"] * dt)
        diff = pr.target - pr.scroll
        if abs(diff) > 0.3:
            pr.scroll += diff * min(1.0, dt * 7)
            pr.update()
        elif diff:
            pr.scroll = pr.target
            pr.update()

    # órdenes externas -------------------------------------------------------
    def on_command(self):
        sock = self.server.nextPendingConnection()
        sock.waitForReadyRead(500)
        cmd = bytes(sock.readAll()).decode().strip()
        sock.disconnectFromServer()
        actions = {
            "toggle": self.toggle, "restart": self.restart, "up": lambda: self.move_line(-1),
            "down": lambda: self.move_line(1), "lock": self.toggle_lock,
            "faster": lambda: self.nudge_speed(10), "slower": lambda: self.nudge_speed(-10),
            "bigger": lambda: self.nudge_font(4), "smaller": lambda: self.nudge_font(-4), "quit": self.quit,
        }
        if cmd in actions:
            actions[cmd]()

    def quit(self):
        self.settings.setValue("geometry", self.prompter.saveGeometry())
        self.voice.stop()
        self.app.quit()


def send_command(cmd: str) -> int:
    app = QApplication(sys.argv[:1])  # noqa: F841
    s = QLocalSocket()
    s.connectToServer(SERVER_NAME)
    if not s.waitForConnected(1000):
        print("El teleprompter no está abierto.")
        return 1
    s.write(cmd.encode())
    s.flush()
    s.waitForBytesWritten(1000)
    s.disconnectFromServer()
    return 0


def main():
    if ARGS.cmd:
        sys.exit(send_command(ARGS.cmd))
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Teleprompter")
    app.setQuitOnLastWindowClosed(False)
    ctl = Controller(app)  # noqa: F841
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
