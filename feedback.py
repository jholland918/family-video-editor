"""Editor feedback and reference correction controls."""
from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QMessageBox, QTimeEdit, QCheckBox)

import benchmark as bench
import speech
from editor import Edit, LEGACY_CATEGORIES, VISUAL_ACTIONS


def time_field(ms, duration):
    field = QTimeEdit()
    field.setDisplayFormat("HH:mm:ss.zzz")
    field.setMaximumTime(QTime.fromMSecsSinceStartOfDay(duration))
    field.setTime(QTime.fromMSecsSinceStartOfDay(ms))
    return field


def surrounding(project, start, end, preferred=speech.MODEL):
    try:
        words = []
        for model in dict.fromkeys([preferred, *speech.models.REPOS]):
            words = speech.cached_words(project.source, model)
            if words:
                break
        words = words or []
    except OSError:
        return ""
    return " ".join(w for w, a, b in words if a < end+2000 and b > start-2000)


class EditDialog(QDialog):
    """Confirm a manual edit and optionally record a missed detection."""

    def __init__(self, parent, edit, previous=None):
        super().__init__(parent)
        self.project = parent.project
        self.model = parent.speech_model
        self.previous = previous if previous and previous["kind"] == "Missed" else None
        self.masked = parent.mask_words.isChecked()
        self.setObjectName("editDialog")
        self.setWindowTitle(parent.save.text())
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        self.start = time_field(edit.start, self.project.duration)
        self.end = time_field(edit.end, self.project.duration)
        form.addRow("Start", self.start)
        form.addRow("End", self.end)
        self.action = QComboBox()
        if self.project.audio:
            self.action.addItem("Mute")
        self.action.addItems(VISUAL_ACTIONS)
        self.action.setCurrentText(edit.action)
        form.addRow("Action", self.action)
        self.category = QComboBox()
        self.category.addItems(bench.CATEGORIES)
        self.category.setCurrentText(edit.category)
        form.addRow("Category", self.category)
        self.label = QLineEdit(edit.label)
        self.label.setPlaceholderText("Short name (optional)")
        form.addRow("Label", self.label)
        self.notes = QLineEdit(edit.notes)
        self.notes.setPlaceholderText("Why are you editing this scene? (optional)")
        form.addRow("Notes", self.notes)
        self.check = QCheckBox("Missed by automatic scan")
        self.check.setToolTip("Save a missed example for Workbench with this edit")
        form.addRow(self.check)
        self.phrase = QLineEdit()
        self.phrase.setPlaceholderText("Exact word or phrase the scan missed")
        self.context = QLineEdit()
        self.context.setPlaceholderText("Nearby dialogue, when available")
        form.addRow("Missed word", self.phrase)
        form.addRow("Scan context", self.context)
        self.context_range = None
        if self.previous:
            self.check.setChecked(True)
            if previous["category"] == "Language":
                self.phrase.setText(previous["phrase"])
            self.context.setText(previous["context"])
            self.context_range = (previous["start"], previous["end"])
        self.start.editingFinished.connect(self.fill_context)
        self.end.editingFinished.connect(self.fill_context)
        self.category.currentTextChanged.connect(self.update_fields)
        self.check.toggled.connect(self.update_fields)
        form.setRowVisible(self.check, previous is None or self.previous is not None)
        self.update_fields()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setObjectName("primary")
        buttons.button(QDialogButtonBox.Save).setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def update_fields(self):
        language = self.category.currentText() == "Language"
        for field in (self.label, self.notes):
            field.setEchoMode(QLineEdit.Password if self.masked and language else QLineEdit.Normal)
        for field in (self.phrase, self.context):
            field.setEchoMode(QLineEdit.Password if self.masked else QLineEdit.Normal)
        report = self.check.isChecked()
        self.layout().setRowVisible(self.phrase, report and language)
        self.layout().setRowVisible(self.context, report)
        self.phrase.setEnabled(report and language)
        if report:
            self.fill_context()
        self.resize(self.width(), self.sizeHint().height())

    def times(self):
        return self.start.time().msecsSinceStartOfDay(), self.end.time().msecsSinceStartOfDay()

    def fill_context(self):
        times = self.times()
        if self.check.isChecked() and not self.context.isModified() and times != self.context_range:
            self.context_range = times
            text = surrounding(self.project, *times, self.model)
            self.context.setText(text or (self.previous["context"] if self.previous else ""))

    def accept(self):
        category = self.category.currentText()
        self.edit = Edit(*self.times(), self.action.currentText(), category=category,
                         label=self.label.text().strip(), notes=self.notes.text().strip())
        try:
            self.edit.validate(self.project.duration, self.project.audio)
        except ValueError as exc:
            QMessageBox.warning(self, "Check timing", str(exc))
            return
        self.record = None
        if self.check.isChecked():
            phrase = self.phrase.text().strip() if category == "Language" else self.edit.label
            if category == "Language" and not speech.tokens(phrase):
                QMessageBox.warning(self, "Check word", "Enter the word or phrase the scan missed.")
                self.phrase.setFocus()
                return
            self.fill_context()
            self.record = bench.event(*self.times(), phrase or category, "Missed", category,
                                      self.context.text())
            if self.previous:
                self.record["id"] = self.previous["id"]
        super().accept()


class EventDialog(QDialog):
    def __init__(self, parent, project, item, *, rejecting=False, masked=False):
        super().__init__(parent)
        self.setWindowTitle("Reject with reason" if rejecting else "Reference event")
        self.resize(475, 310)
        self.project, self.item = project, item
        self.rejecting = rejecting
        form = QFormLayout(self)
        self.start = time_field(item["start"], project.duration)
        self.end = time_field(item["end"], project.duration)
        form.addRow("Start", self.start)
        form.addRow("End", self.end)
        self.category = QComboBox()
        self.category.addItems(bench.CATEGORIES)
        self.category.setCurrentText(LEGACY_CATEGORIES.get(item["category"], item["category"]))
        form.addRow("Category", self.category)
        self.kind = QComboBox()
        if rejecting:
            self.kind.addItems(["No reason", *bench.REJECTION_REASONS])
            form.insertRow(0, "Decision", self.kind)
        else:
            self.kind.addItems(bench.KINDS)
            self.kind.setCurrentText(item["kind"])
            form.addRow("Decision", self.kind)
        self.phrase = QLineEdit(item["phrase"])
        self.phrase.setPlaceholderText("One occurrence per event")
        self.context = QLineEdit(item["context"])
        if masked:
            self.context.setEchoMode(QLineEdit.Password)
            if item["category"] == "Language":
                self.phrase.setEchoMode(QLineEdit.Password)
        form.addRow("Word or label", self.phrase)
        form.addRow("Context or note", self.context)
        note = QLabel("No reason dismisses the suggestion without recording feedback. "
                      "Choosing a reason saves a Workbench example. Neither creates an edit." if rejecting else
                      "Use the exact spoken interval, without extra padding. Only language events "
                      "in reviewed intervals count toward speech results.")
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        if rejecting:
            buttons.button(QDialogButtonBox.Ok).setText("Reject")
            self.kind.currentIndexChanged.connect(self.show_reason_fields)
            self.show_reason_fields()
            self.kind.setFocus()

    def show_reason_fields(self):
        for field in (self.start, self.end, self.category, self.phrase, self.context):
            self.layout().setRowVisible(field, self.kind.currentIndex() != 0)
        self.resize(self.width(), self.sizeHint().height())

    def accept(self):
        if self.rejecting and self.kind.currentIndex() == 0:
            self.record = None
            return super().accept()
        start = self.start.time().msecsSinceStartOfDay()
        end = self.end.time().msecsSinceStartOfDay()
        phrase = self.phrase.text().strip()
        category = self.category.currentText()
        if start >= end or (category == "Language" and not speech.tokens(phrase)):
            QMessageBox.warning(self, "Check event", "Enter the spoken word and a valid time range.")
            return
        self.record = dict(self.item, start=start, end=end, phrase=phrase or category,
                           category=category, kind=self.kind.currentText(),
                           context=self.context.text().strip())
        super().accept()
