"""Editor feedback and reference correction controls."""
from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QMessageBox, QTimeEdit)

import benchmark as bench
import speech
from editor import Edit, VISUAL_ACTIONS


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


class EventDialog(QDialog):
    def __init__(self, parent, project, item, *, report=False, rejecting=False, masked=False):
        super().__init__(parent)
        self.setWindowTitle("Report missed detection" if report else
                            "Reject with reason" if rejecting else "Reference event")
        self.resize(475, 310)
        self.project, self.item = project, item
        self.report = report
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
            if not report:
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
        self.action = QComboBox()
        if report:
            self.category.currentTextChanged.connect(self.actions)
            self.actions(self.category.currentText())
            form.addRow("Edit to save", self.action)
        note = QLabel("This adds a saved edit and a missed example to this project." if report else
                      "No reason dismisses the suggestion without recording feedback. "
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

    def actions(self, category):
        self.action.clear()
        self.action.addItems(["Mute", "Skip"] if category == "Language" else VISUAL_ACTIONS)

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
        if self.report:
            self.edit = Edit(start, end, self.action.currentText(), phrase if category == "Language" else "")
        super().accept()
