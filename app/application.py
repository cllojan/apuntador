"""La app: crea las piezas, las conecta y decide qué hace cada acción.

Flujo principal:
    VoiceEngine.heard ─► SpeechFollower/Tracker ─► PrompterWindow.scroll_to_token
    ObsClient.changed ─► Status ─► botones de grabación (barra) y estado (panel)
    botones / teclas / --cmd ─► trigger("<acción>") ─► App.handlers[...]
    Settings.changed ─► cada pieza reacciona a los ajustes que le importan

Las vistas no se llaman entre sí: hablan con la app mediante ``trigger`` y señales.
"""
from __future__ import annotations

from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from .actions import ACTIONS, BY_ID, COMMANDS
from .config import Settings
from .constants import PROJECT_DIR, SAMPLE_SCRIPT
from .core import ScriptDocument, SpeechFollower, Tracker
from .desktop.global_shortcuts import GlobalShortcuts
from .desktop.ipc import CommandServer
from .desktop.kwin import KWinHoverFocus
from .desktop.obs import ObsClient
from .status import Status
from .ui.control_bar import ControlBar
from .ui.editor import ScriptEditor
from .ui.panel import Panel
from .ui.prompter import PrompterWindow
from .ui.shortcuts_dialog import ShortcutsDialog
from .voice.engine import VoiceEngine

DEFAULT_GEOMETRY = (900, 320)  # tamaño inicial del cuadro del texto (centrado arriba)
SPEED_STEP = 10
FONT_STEP = 4


def _microphones() -> list[tuple[int, str]]:
    try:
        import sounddevice as sd

        from .voice.audio import input_devices
        return input_devices(sd)
    except Exception:  # noqa: BLE001
        return []


class App(QObject):
    def __init__(self, qapp: QApplication, args):
        super().__init__()
        self.qapp = qapp
        self.settings = Settings()
        self.status = Status()
        self.document = ScriptDocument("")
        self.tracker = Tracker([])
        self.follower = SpeechFollower(self.tracker)

        prefs = self.settings.prefs
        self.voice = VoiceEngine(args.model)
        self.voice.use_grammar = prefs.grammar
        self.voice.auto_gain = prefs.auto_gain
        self.hover = KWinHoverFocus()
        self.obs = ObsClient()
        self.global_keys = GlobalShortcuts()

        self.prompter = PrompterWindow(self.settings)
        self.bar = ControlBar(self.settings, self.status, self.prompter, self.trigger, focusable=self.hover.active)
        self.panel = Panel(self.settings, self.status, self.trigger, _microphones())

        self.handlers = {
            "toggle": self.toggle,
            "restart": self.restart,
            "up": partial(self.move_line, -1),
            "down": partial(self.move_line, 1),
            "lock": self.toggle_lock,
            "faster": partial(self.settings.nudge, "speed", SPEED_STEP),
            "slower": partial(self.settings.nudge, "speed", -SPEED_STEP),
            "bigger": partial(self.settings.nudge, "font_size", FONT_STEP),
            "smaller": partial(self.settings.nudge, "font_size", -FONT_STEP),
            "record": self.obs.start_record,
            "record_pause": self.obs.toggle_pause,
            "record_stop": self.obs.stop_record,
            "open": self.open_dialog,
            "edit": self.edit_script,
            "shortcuts": self.edit_shortcuts,
            "show": self.panel.bring_to_front,
            "quit": self.quit,
        }
        missing = set(COMMANDS) - set(self.handlers)
        assert not missing, f"acciones sin implementar en App.handlers: {missing}"

        self._connect()
        for window in (self.panel, self.prompter, self.bar):  # no en el editor: ahí se escribe
            self._install_shortcuts(window)
        self.commands = CommandServer(self)
        self.commands.command.connect(self.trigger)

        self._restore_geometry()
        self.load_document(self._initial_document(args.script))
        self.prompter.show()
        self.bar.setVisible(prefs.show_bar)
        self.panel.resize(420, 600)
        self.panel.show()
        self.voice.start()
        self.obs.set_enabled(prefs.obs)
        self._apply_global_shortcuts(self.settings.global_shortcuts(), at_startup=True)

    # cableado ---------------------------------------------------------------------
    def _connect(self):
        self.voice.status.connect(self.panel.show_status)
        self.voice.level.connect(self.panel.show_level)
        self.voice.heard.connect(self._on_heard)
        self.panel.device_selected.connect(self.voice.set_device)
        self.panel.closed.connect(self.quit)
        self.prompter.user_scrolled.connect(self._jump_to)
        self.settings.changed.connect(self._on_setting)
        self.obs.changed.connect(self._on_obs)
        self.global_keys.activated.connect(self.trigger)

    def _install_shortcuts(self, window: QWidget):
        for action in ACTIONS:
            for key in action.keys:
                QShortcut(QKeySequence(key), window).activated.connect(partial(self.trigger, action.id))

    def trigger(self, action_id: str):
        handler = self.handlers.get(action_id)
        if handler:
            handler()

    @property
    def voice_mode(self) -> bool:
        return self.settings.prefs.mode == "voz"

    # guion --------------------------------------------------------------------------
    def _initial_document(self, cli_path: str | None) -> ScriptDocument:
        for candidate in (cli_path, self.settings.load("script_path"), PROJECT_DIR / "guion.txt"):
            if candidate and Path(candidate).is_file():
                return ScriptDocument.from_file(Path(candidate))
        return ScriptDocument(SAMPLE_SCRIPT)

    def load_document(self, doc: ScriptDocument):
        self.document = doc
        self.tracker = Tracker(doc.tokens)
        self.follower = SpeechFollower(self.tracker)
        self.voice.set_vocab(doc.vocabulary)
        self.prompter.set_tokens(doc.tokens)
        self.panel.show_file(doc.label)
        if doc.path:
            self.settings.save("script_path", str(doc.path))
        if self.voice_mode:
            self._follow_voice()

    def open_dialog(self):
        fn, _ = QFileDialog.getOpenFileName(self.panel, "Abrir guion", str(PROJECT_DIR),
                                            "Texto (*.txt *.md);;Todos (*)")
        if fn:
            self.load_document(ScriptDocument.from_file(Path(fn)))

    def edit_script(self):
        dlg = ScriptEditor(self.panel, self.document.text)
        if not dlg.exec():
            return
        path = self.document.path
        if path is None:
            fn, _ = QFileDialog.getSaveFileName(self.panel, "Guardar guion", str(PROJECT_DIR / "guion.txt"),
                                                "Texto (*.txt)")
            if not fn:
                return
            path = Path(fn)
        self.load_document(self.document.save(dlg.text(), path))

    # reproducción ---------------------------------------------------------------------
    def toggle(self):
        self.status.update(playing=not self.status.playing)
        if self.status.playing:
            self.voice.reset()
            self.follower.reset()
        self._apply_motion()

    def restart(self):
        self.tracker.set_token(0)
        self.follower.reset()
        self.voice.reset()
        self.prompter.scroll_to_top()
        self._highlight()

    def move_line(self, delta: int):
        self._jump_to(self.prompter.step_line(delta))

    def _jump_to(self, token: int):
        """El usuario movió el texto a mano: en modo voz, seguir desde ahí."""
        if self.voice_mode:
            self.tracker.set_token(token)
            self.follower.reset()
            self.voice.reset()
            self._follow_voice()

    def toggle_lock(self):
        locked = not self.prompter.locked
        self.prompter.set_locked(locked)
        self.status.update(locked=locked)

    def _apply_motion(self):
        """Quién mueve el texto según el modo: la voz, la velocidad fija o nadie."""
        playing, mode = self.status.playing, self.settings.prefs.mode
        self.voice.listening = playing and mode == "voz"
        self.prompter.auto_speed = self.settings.prefs.speed if playing and mode == "auto" else 0.0

    # voz -------------------------------------------------------------------------------
    def _on_heard(self, text: str, final: bool):
        moved = self.follower.feed(text, final, track=self.voice_mode)
        self.panel.show_heard(self.follower.heard)
        if moved:
            self._follow_voice()

    def _follow_voice(self):
        self.prompter.scroll_to_token(self.tracker.current_token)
        self._highlight()

    def _highlight(self):
        self.prompter.set_current_token(self.tracker.current_token if self.voice_mode else -1)

    # ajustes ---------------------------------------------------------------------------
    def _on_setting(self, key: str):
        prefs = self.settings.prefs
        if key == "mode":
            if self.voice_mode:
                self.tracker.set_token(self.prompter.token_at_reading_line())
                self._follow_voice()
            else:
                self._highlight()
            self._apply_motion()
        elif key == "speed":
            self._apply_motion()
        elif key == "grammar":
            self.voice.set_grammar(prefs.grammar)
        elif key == "auto_gain":
            self.voice.auto_gain = prefs.auto_gain
        elif key == "show_bar":
            self.bar.setVisible(prefs.show_bar)
        elif key == "obs":
            self.obs.set_enabled(prefs.obs)

    # atajos globales -------------------------------------------------------------------
    def edit_shortcuts(self):
        ShortcutsDialog(self.panel, self.settings.global_shortcuts(), self._apply_global_shortcuts,
                        self.global_keys.available).exec()

    def _apply_global_shortcuts(self, wanted: dict[str, str], at_startup: bool = False) -> dict[str, str]:
        """Registra los atajos; guarda solo los que se pudieron asignar. Devuelve los problemas."""
        errors = self.global_keys.apply(wanted)
        if not at_startup:
            self.settings.set_global_shortcuts({a: k for a, k in wanted.items() if a not in errors})
        problems = [f"{BY_ID[a].label} ({wanted[a]}): {msg}" for a, msg in errors.items() if a in BY_ID]
        self.panel.show_shortcut_problems("Atajos sin asignar: " + "; ".join(problems) if problems else "")
        return errors

    # OBS -------------------------------------------------------------------------------
    def _on_obs(self):
        obs = self.obs
        self.status.update(obs_connected=obs.connected, recording=obs.recording, rec_paused=obs.paused,
                           rec_time=obs.timecode, obs_message=obs.message)

    # ventana y salida ------------------------------------------------------------------
    def _restore_geometry(self):
        geo = self.settings.load("geometry")
        if geo:
            self.prompter.restoreGeometry(geo)
            return
        w, h = DEFAULT_GEOMETRY
        scr = self.qapp.primaryScreen().availableGeometry()
        self.prompter.setGeometry(scr.x() + (scr.width() - w) // 2, scr.y() + 20, w, h)

    def quit(self):
        self.settings.save("geometry", self.prompter.saveGeometry())
        self.hover.unload()
        self.global_keys.release()
        self.voice.stop()
        self.qapp.quit()
