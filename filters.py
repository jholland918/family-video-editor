import json

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPlainTextEdit, QSpinBox, QCheckBox, QMessageBox,
    QDialogButtonBox, QPushButton,
)

from editor import atomic_json
from speech import DEFAULTS, SETTINGS, tokens


class Filters(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Language filters")
        self.resize(430, 480)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Words and phrases  ·  One per line"))
        self.words = QPlainTextEdit()
        layout.addWidget(self.words)
        defaults = QPushButton("Restore starter list")
        defaults.clicked.connect(lambda: self.fill(DEFAULTS))
        layout.addWidget(defaults)
        layout.addWidget(QLabel("Extra silence before and after each match"))
        self.padding = QSpinBox()
        self.padding.setRange(0, 2000)
        self.padding.setSingleStep(25)
        self.padding.setSuffix(" ms")
        layout.addWidget(self.padding)
        self.reset = QCheckBox("Review previously dismissed matches again")
        layout.addWidget(self.reset)
        note = QLabel("Scans the first audio track in English. A repeat scan replaces pending "
                      "suggestions and keeps saved edits. Speech recognition can miss words.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Save and scan")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        try:
            self.fill(json.loads(SETTINGS.read_text(encoding="utf8")) if SETTINGS.exists() else DEFAULTS)
        except (OSError, ValueError, TypeError, KeyError):
            self.fill(DEFAULTS)
            note.setText("Unable to read filters.local.json. Saving replaces it with the list above.")

    def fill(self, settings):
        self.words.setPlainText("\n".join(settings["words"]))
        self.padding.setValue(settings["padding"])

    def accept(self):
        words = [w.strip() for w in self.words.toPlainText().splitlines() if tokens(w)]
        if not words:
            QMessageBox.warning(self, "No words", "Enter at least one word or phrase.")
            return
        self.settings = dict(words=words, padding=self.padding.value())
        try:
            atomic_json(SETTINGS, self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "Unable to save filters", str(exc))
            return
        super().accept()
