"""Editor feedback and reference correction controls."""
from PySide6.QtCore import Qt, QTime
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QMessageBox, QTimeEdit, QCheckBox, QWidget)

import benchmark as bench
import speech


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


class MissedDetection(QWidget):
    def __init__(self, action, mask_words):
        super().__init__(objectName="missedDetection")
        self.action = action
        self.mask_words = mask_words
        self.check = QCheckBox("Missed by automatic scan")
        self.check.setToolTip("Save a missed example for Workbench with this edit")
        self.check.setFocusPolicy(Qt.NoFocus)
        self.category = QComboBox()
        self.phrase = QLineEdit()
        self.label = QLabel()
        self.label.setBuddy(self.phrase)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow(self.check)
        form.addRow("Category", self.category)
        form.addRow(self.label, self.phrase)
        self.check.toggled.connect(self.show_fields)
        self.action.currentTextChanged.connect(self.set_categories)
        self.category.currentTextChanged.connect(self.update_label)
        self.mask_words.toggled.connect(self.update_label)
        self.reset(None)

    def show_fields(self, checked):
        self.layout().setRowVisible(self.category, checked)
        self.layout().setRowVisible(self.phrase, checked)

    def set_categories(self, action):
        categories = bench.CATEGORIES
        if action == "Mute":
            categories = ("Language",)
        elif action != "Skip":
            categories = categories[1:]
        previous = self.category.currentText()
        self.category.clear()
        self.category.addItems(categories)
        if previous in categories:
            self.category.setCurrentText(previous)

    def update_label(self):
        language = self.category.currentText() == "Language"
        self.label.setText("Word or phrase" if language else "Label")
        self.phrase.setPlaceholderText("Required" if language else "Optional")
        self.phrase.setEchoMode(QLineEdit.Password if self.mask_words.isChecked() else QLineEdit.Normal)

    def reset(self, note):
        missed = note and note["kind"] == "Missed"
        self.setVisible(note is None or bool(missed))
        self.check.setChecked(bool(missed))
        self.show_fields(bool(missed))
        self.set_categories(self.action.currentText())
        default = "Language" if self.action.currentText() == "Mute" else "Nudity"
        self.category.setCurrentText(note["category"] if missed else default)
        phrase = note["phrase"] if missed else ""
        if missed and note["category"] != "Language" and phrase == note["category"]:
            phrase = ""
        self.phrase.setText(phrase)

    def example(self, project, edit, model, previous):
        category = self.category.currentText()
        phrase = self.phrase.text().strip()
        if category == "Language" and not speech.tokens(phrase):
            self.phrase.setFocus()
            raise ValueError("Enter the word or phrase the scan missed.")
        context = surrounding(project, edit.start, edit.end, model)
        record = bench.event(edit.start, edit.end, phrase or category, "Missed", category, context)
        if previous:
            record["id"] = previous["id"]
            if not context:
                record["context"] = previous["context"]
        return record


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
        self.category.setCurrentText(item["category"])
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
