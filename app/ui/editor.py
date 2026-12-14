"""Diálogo para escribir o pegar el guion."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout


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

    def text(self) -> str:
        return self.edit.toPlainText()
