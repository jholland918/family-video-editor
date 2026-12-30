"""Review and correct a pasted scene checklist before saving it."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHeaderView, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

import scenes


class SceneChecklist(QDialog):
    def __init__(self, editor, entries):
        super().__init__(editor)
        self.project = editor.project
        self.jump_row = None
        self.entries = entries
        self.setWindowTitle(f"Scene checklist • {self.project.source.name}")
        self.setObjectName("sceneChecklist")
        self.resize(870, 620)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Scene checklist", objectName="title"))
        layout.addWidget(QLabel("Paste one scene per line. Include a time or range if you know it."))
        self.paste = QPlainTextEdit()
        self.paste.setPlaceholderText("38:25   Pirate town\nMermaids   49–53 minutes\nSword fight")
        self.paste.setMaximumHeight(82)
        layout.addWidget(self.paste)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        self.add = QPushButton("Add to list")
        self.add.setEnabled(False)
        self.add.clicked.connect(self.append_text)
        tools.addWidget(self.add)
        self.count = QLabel(objectName="accent")
        tools.addWidget(self.count)
        tools.addStretch()
        self.remove = QPushButton("Remove selected")
        self.remove.clicked.connect(self.remove_row)
        tools.addWidget(self.remove)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Status", "Scene", "Start", "End"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(39)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 165)
        for column in (2, 3):
            self.table.setColumnWidth(column, 145)
        layout.addWidget(self.table, 1)
        self.original = QPlainTextEdit()
        self.original.setReadOnly(True)
        self.original.setMaximumHeight(62)
        self.original.setPlaceholderText("Select a scene to check the original pasted line.")
        self.original.setAccessibleName("Original pasted line")
        layout.addWidget(self.original)
        layout.addWidget(QLabel("Double-click to correct a label or time. Use MM:SS or H:MM:SS. Both times are optional."))
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addWidget(QLabel("This list stays separate from edits and exports."))
        footer.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.save = QPushButton("Save checklist", objectName="primary")
        self.save.clicked.connect(self.accept)
        self.add.setToolTip("Review the parsed scenes below before saving")
        self.paste.textChanged.connect(self.paste_changed)
        footer.addWidget(self.save)
        self.jump = QPushButton("Save and go to scene", objectName="primary")
        self.jump.clicked.connect(self.go_to_scene)
        footer.addWidget(self.jump)
        for button in (self.add, self.remove, self.save, self.jump, cancel):
            button.setAutoDefault(False)
        self.table.currentCellChanged.connect(self.selection)
        self.append_rows(entries)
        self.table.itemChanged.connect(self.changed)
        self.dirty = False
        self.paste.setFocus()

    def paste_changed(self):
        pending = bool(self.paste.toPlainText().strip())
        self.add.setEnabled(pending)
        self.save.setDisabled(pending)
        self.jump.setEnabled(not pending and self.table.currentRow() >= 0)

    def append_rows(self, entries):
        first = self.table.rowCount()
        self.table.blockSignals(True)
        for entry in entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            status = QComboBox()
            status.addItems(scenes.STATES)
            status.setCurrentText(entry.status)
            status.currentIndexChanged.connect(self.changed)
            self.table.setCellWidget(row, 0, status)
            for col, text in enumerate((entry.label, scenes.stamp(entry.start), scenes.stamp(entry.end)), 1):
                self.table.setItem(row, col, QTableWidgetItem(text))
            self.table.item(row, 1).setData(Qt.UserRole, entry.original)
        self.table.blockSignals(False)
        if entries:
            self.table.setCurrentCell(first, 1)
        self.selection()
        self.changed()

    def append_text(self):
        entries = scenes.parse_list(self.paste.toPlainText())
        if not entries:
            QMessageBox.warning(self, "Check pasted text", "Enter at least one scene description.")
            return
        self.append_rows(entries)
        self.paste.clear()

    def selection(self):
        row = self.table.currentRow()
        self.remove.setEnabled(row >= 0)
        self.jump.setEnabled(row >= 0 and not self.add.isEnabled())
        self.original.setPlainText(self.table.item(row, 1).data(Qt.UserRole) if row >= 0 else "")

    def changed(self):
        self.dirty = True
        total = self.table.rowCount()
        remaining = sum(self.table.cellWidget(i, 0).currentText() == "Still looking" for i in range(total))
        self.count.setText(f"{remaining} of {total} still looking")

    def remove_row(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            self.selection()
            self.changed()

    def go_to_scene(self):
        self.jump_row = self.table.currentRow()
        self.accept()
        if not self.result():
            self.jump_row = None

    def accept(self):
        entries = []
        for row in range(self.table.rowCount()):
            status = self.table.cellWidget(row, 0).currentText()
            label = self.table.item(row, 1).text().strip()
            try:
                start = scenes.parse_clock(self.table.item(row, 2).text())
                end = scenes.parse_clock(self.table.item(row, 3).text())
                original = self.table.item(row, 1).data(Qt.UserRole)
                entry = scenes.Scene(label, start, end, original, status)
                entry.validate(self.project.duration)
            except ValueError as exc:
                self.table.setCurrentCell(row, 1 if not label else 2)
                QMessageBox.warning(self, "Check scene", f"Row {row+1}. {exc}")
                return
            entries.append(entry)
        try:
            scenes.save(self.project, entries)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot save checklist", str(exc))
            return
        self.entries = entries
        super().accept()

    def reject(self):
        if self.dirty or self.paste.toPlainText().strip():
            answer = QMessageBox.question(self, "Discard changes?", "Discard unsaved checklist changes?",
                                          QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
            if answer != QMessageBox.Discard:
                return
        super().reject()
