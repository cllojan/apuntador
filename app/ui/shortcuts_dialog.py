"""Ventana "Atajos de teclado": el usuario elige una combinación global para cada acción.

Los atajos globales funcionan aunque la ventana activa sea otra (Canva, VS Code, OBS…).
Al guardar se aplican con ``apply`` (lo da la app); si alguno no se puede asignar (lo usa
otra app, es una tecla sola…), se marca en rojo y la ventana sigue abierta.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGridLayout, QKeySequenceEdit, QLabel, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from ..actions import ACTIONS
from .labels import keys_text

PORTABLE = QKeySequence.SequenceFormat.PortableText
ERROR_STYLE = "color: #d33"


class ShortcutsDialog(QDialog):
    def __init__(self, parent, current: dict[str, str], apply: Callable[[dict[str, str]], dict[str, str]],
                 available: bool):
        super().__init__(parent)
        self.setWindowTitle("Atajos de teclado")
        self.resize(620, 560)
        self._apply = apply
        self.edits: dict[str, QKeySequenceEdit] = {}
        self.errors: dict[str, QLabel] = {}

        lay = QVBoxLayout(self)
        intro = QLabel(
            "<b>Atajos globales</b>: funcionan aunque estés en otra ventana (Canva, VS Code, OBS…). "
            "Haz clic en una casilla y pulsa la combinación, por ejemplo <i>Ctrl+Alt+Espacio</i> o <i>F8</i>. "
            "La columna de la derecha son las teclas que ya funcionan dentro de la app."
            if available else
            "<b>Los atajos globales solo están disponibles en KDE Plasma.</b> En otros escritorios, crea "
            "atajos del sistema que ejecuten <code>teleprompter.py --cmd &lt;acción&gt;</code> (ver README).")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        for col, title in enumerate(("Acción", "Atajo global", "", "Dentro de la app")):
            header = QLabel(f"<b>{title}</b>")
            grid.addWidget(header, 0, col)
        row = 1
        for action in ACTIONS:
            edit = QKeySequenceEdit(QKeySequence(current.get(action.id, "")))
            edit.setMaximumSequenceLength(1)
            edit.setEnabled(available)
            clear = QPushButton("✕")
            clear.setToolTip("Quitar el atajo")
            clear.setFixedWidth(32)
            clear.setEnabled(available)
            clear.clicked.connect(edit.clear)
            error = QLabel()
            error.setStyleSheet(ERROR_STYLE)
            error.setWordWrap(True)
            error.hide()
            local = QLabel(keys_text(action.keys))
            local.setStyleSheet("color: gray")
            grid.addWidget(QLabel(action.label), row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(clear, row, 2)
            grid.addWidget(local, row, 3)
            grid.addWidget(error, row + 1, 1, 1, 3)
            self.edits[action.id] = edit
            self.errors[action.id] = error
            row += 2
        grid.setColumnStretch(1, 1)
        scroll = QScrollArea()
        scroll.setWidget(grid_host)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        lay.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(available)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def shortcuts(self) -> dict[str, str]:
        result = {}
        for action_id, edit in self.edits.items():
            text = edit.keySequence().toString(PORTABLE)
            if text:
                result[action_id] = text
        return result

    def _save(self):
        wanted = self.shortcuts()
        errors = duplicates(wanted)
        if not errors:
            errors = self._apply(wanted)
        for action_id, label in self.errors.items():
            label.setText(errors.get(action_id, ""))
            label.setVisible(action_id in errors)
        if not errors:
            self.accept()


def duplicates(shortcuts: dict[str, str]) -> dict[str, str]:
    """La misma combinación en dos acciones → error en las dos."""
    by_key: dict[str, list[str]] = {}
    for action_id, sequence in shortcuts.items():
        by_key.setdefault(sequence, []).append(action_id)
    return {a: "Esta combinación ya está en otra acción" for ids in by_key.values() if len(ids) > 1 for a in ids}
