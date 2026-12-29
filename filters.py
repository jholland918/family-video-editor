import json
from pathlib import Path

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPlainTextEdit, QSpinBox, QCheckBox, QMessageBox,
    QDialogButtonBox, QPushButton, QHBoxLayout, QComboBox, QInputDialog, QFileDialog,
    QTabWidget, QWidget,
)

import speech_models as models
from model_dialog import ModelDialog
from help_dialog import show_help
from editor import atomic_json
from speech import DEFAULTS, SETTINGS, TIMINGS, tokens


class Filters(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Language filters")
        self.resize(525, 610)
        root = QVBoxLayout(self)
        model_row = QHBoxLayout()
        model_row.addWidget(QLabel("Speech model"))
        self.model = QComboBox()
        self.model.addItems(list(models.REPOS))
        model_row.addWidget(self.model, 1)
        manage = QPushButton("Manage models")
        manage.clicked.connect(self.manage)
        model_row.addWidget(manage)
        root.addLayout(model_row)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        dictionary = QWidget()
        self.tabs.addTab(dictionary, "Words and timing")
        layout = QVBoxLayout(dictionary)
        self.profile = QComboBox()
        layout.addWidget(QLabel("Filter profile"))
        controls = QHBoxLayout()
        controls.addWidget(self.profile, 1)
        for label, method in [("Duplicate", self.duplicate), ("Delete", self.remove)]:
            button = QPushButton(label)
            button.clicked.connect(method)
            controls.addWidget(button)
        layout.addLayout(controls)
        layout.addWidget(QLabel("One family per line. Separate variants with | (for example, color | colour)."))
        self.words = QPlainTextEdit()
        layout.addWidget(self.words, 1)
        defaults = QPushButton("Restore starter list")
        defaults.clicked.connect(lambda: self.fill(DEFAULTS))
        layout.addWidget(defaults)
        padding_row = QHBoxLayout()
        padding_row.addWidget(QLabel("Base padding"))
        self.padding = QSpinBox()
        self.padding.setRange(0, 2000)
        self.padding.setSingleStep(25)
        self.padding.setSuffix(" ms")
        padding_row.addWidget(self.padding)
        layout.addLayout(padding_row)
        self.timing = QComboBox()
        for key, text in TIMINGS.items():
            self.timing.addItem(text, key)
        self.timing.setToolTip("Fixed adds equal padding. Limit stops at adjacent words. "
                               "Favor ending puts 25% before and 75% after.")
        padding_row.addWidget(self.timing)
        subtitle_page = QWidget()
        self.tabs.addTab(subtitle_page, "Subtitles")
        layout = QVBoxLayout(subtitle_page)
        self.sources = QComboBox()
        self.sources.addItem("Speech only", None)
        project = parent.project
        if project:
            for index, lang in project.subtitles:
                self.sources.addItem(f"Embedded text {index} ({lang})", index)
            for ext in (".srt", ".en.srt", ".eng.srt"):
                file = project.source.with_suffix(ext)
                if file.is_file():
                    self.sources.addItem(file.name, str(file))
        layout.addWidget(QLabel("Optional subtitles"))
        source_row = QHBoxLayout()
        source_row.addWidget(self.sources, 1)
        browse = QPushButton("Open SRT")
        browse.clicked.connect(self.browse)
        source_row.addWidget(browse)
        layout.addLayout(source_row)
        self.only = QCheckBox("Subtitles only (skip speech recognition)")
        self.only.setEnabled(False)
        layout.addWidget(self.only)
        self.align = QCheckBox("Estimate a constant offset from shared dialogue")
        self.align.setChecked(True)
        layout.addWidget(self.align)
        offset_row = QHBoxLayout()
        offset_row.addWidget(QLabel("Additional subtitle shift"))
        self.shift = QSpinBox()
        self.shift.setRange(-120000, 120000)
        self.shift.setSuffix(" ms")
        self.shift.setSingleStep(100)
        offset_row.addWidget(self.shift)
        layout.addLayout(offset_row)
        self.sources.currentIndexChanged.connect(self.subtitle_controls)
        self.only.toggled.connect(self.subtitle_controls)
        layout.addWidget(QLabel("Positive shifts move captions later. Negative shifts move them earlier."))
        layout.addStretch()
        layout = root
        self.gpu = QCheckBox("Use NVIDIA GPU when available")
        self.gpu.setChecked(True)
        self.subtitle_controls()
        layout.addWidget(self.gpu)
        self.reset = QCheckBox("Review previously dismissed matches again")
        layout.addWidget(self.reset)
        note = QLabel("Speech uses the first audio track in English. Rescanning replaces pending language "
                      "suggestions and keeps saved edits. Detection can miss words.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Save and scan")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.addButton(QDialogButtonBox.Help)
        buttons.helpRequested.connect(self.open_help)
        QShortcut(QKeySequence("F1"), self).activated.connect(self.open_help)
        layout.addWidget(buttons)
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf8")) if SETTINGS.exists() else DEFAULTS
            self.profiles = data.get("profiles", {"Family": data})
            self.active = data.get("active", "Family")
            self.gpu.setChecked(data.get("gpu", True))
            self.model.setCurrentText(data.get("model", models.DEFAULT))
            self.fill(self.profiles[self.active])
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.profiles = {"Family": DEFAULTS}
            self.active = "Family"
            self.fill(DEFAULTS)
            note.setText("Unable to read filters.local.json. Saving replaces it with the list above.")
        self.profile.addItems(list(self.profiles))
        self.profile.setCurrentText(self.active)
        self.profile.currentTextChanged.connect(self.switch)

    def subtitle_controls(self):
        selected = self.sources.currentIndex() > 0
        use_speech = not (selected and self.only.isChecked())
        self.only.setEnabled(selected)
        self.align.setEnabled(selected and use_speech)
        self.shift.setEnabled(selected)
        self.model.setEnabled(use_speech)
        self.gpu.setEnabled(use_speech)

    def manage(self):
        dialog = ModelDialog(self, self.model.currentText())
        dialog.exec()
        dialog.deleteLater()

    def open_help(self):
        show_help(self, "Use subtitles" if self.tabs.currentIndex() or self.sources.currentIndex() > 0 else "Scan language")

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open subtitles", "", "SubRip (*.srt)")
        if path:
            self.sources.addItem(Path(path).name, path)
            self.sources.setCurrentIndex(self.sources.count()-1)

    def fill(self, settings):
        self.words.setPlainText("\n".join(settings["words"]))
        self.padding.setValue(settings["padding"])
        self.timing.setCurrentIndex(max(0, self.timing.findData(settings.get("timing", "fixed"))))

    def capture(self):
        words = [w.strip() for w in self.words.toPlainText().splitlines() if tokens(w)]
        return dict(words=words, padding=self.padding.value(), timing=self.timing.currentData())

    def switch(self, name):
        self.profiles[self.active] = self.capture()
        self.active = name
        self.fill(self.profiles[name])

    def duplicate(self):
        name, ok = QInputDialog.getText(self, "Duplicate profile", "Name for this copy")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.profiles:
            QMessageBox.warning(self, "Profile exists", "Choose a different name.")
            return
        self.profiles[name] = self.capture()
        self.profile.addItem(name)
        self.profile.setCurrentText(name)

    def remove(self):
        if len(self.profiles) <= 1:
            return
        name = self.active
        if QMessageBox.question(self, "Delete profile", f"Remove {name} from your profiles?") == QMessageBox.Yes:
            self.profile.removeItem(self.profile.currentIndex())
            del self.profiles[name]

    def accept(self):
        current = self.capture()
        if not current["words"]:
            QMessageBox.warning(self, "No words", "Enter at least one word or phrase.")
            return
        self.profiles[self.active] = current
        gpu = self.gpu.isChecked()
        model = self.model.currentText()
        self.settings = dict(current, gpu=gpu, model=model, subtitles=self.sources.currentData(),
                             align=self.align.isChecked(), shift=self.shift.value(),
                             only=self.only.isEnabled() and self.only.isChecked())
        try:
            atomic_json(SETTINGS, dict(profiles=self.profiles, active=self.active, gpu=gpu, model=model))
        except OSError as exc:
            QMessageBox.warning(self, "Unable to save filters", str(exc))
            return
        super().accept()
