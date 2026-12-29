from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QLabel, QComboBox, QSpinBox, QCheckBox, QDialogButtonBox,
)

from editor import VISUAL_ACTIONS
from help_dialog import show_help
from visual import DEFAULTS


class VisualDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Scan visuals")
        self.setMinimumWidth(430)
        layout = QFormLayout(self)
        layout.setSpacing(14)
        layout.addRow(QLabel("Find possible nudity", objectName="title"))
        info = QLabel("The local scan looks for exposed breasts, buttocks and genitals. "
                      "Brief scenes can be missed. Each match needs your approval.")
        info.setWordWrap(True)
        layout.addRow(info)
        self.fps = QComboBox()
        for rate in (1, 2, 4):
            self.fps.addItem(f"{rate} per second", rate)
        self.fps.setCurrentIndex(self.fps.findData(DEFAULTS["fps"]))
        layout.addRow("Frames to check", self.fps)
        self.threshold = QSpinBox()
        self.threshold.setRange(30, 95)
        self.threshold.setSingleStep(5)
        self.threshold.setSuffix("%")
        self.threshold.setValue(DEFAULTS["threshold"])
        layout.addRow("Minimum score", self.threshold)
        layout.addRow(QLabel("Lower scores include more matches and more false alarms."))
        self.padding = QSpinBox()
        self.padding.setRange(0, 5000)
        self.padding.setSingleStep(100)
        self.padding.setSuffix(" ms")
        self.padding.setValue(DEFAULTS["padding"])
        layout.addRow("Extra time on each side", self.padding)
        self.action = QComboBox()
        self.action.addItems(VISUAL_ACTIONS)
        layout.addRow("Suggested edit", self.action)
        self.reset = QCheckBox("Revisit visual decisions")
        layout.addRow(self.reset)
        note = QLabel("Rescanning replaces pending visual suggestions. Saved edits and language "
                      "suggestions stay in place. The scan saves scores and times without images.")
        note.setWordWrap(True)
        layout.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Help)
        buttons.button(QDialogButtonBox.Ok).setText("Start scan")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.help)
        QShortcut(QKeySequence("F1"), self).activated.connect(self.help)
        layout.addRow(buttons)

    def help(self):
        show_help(self, "Scan visuals")

    def settings(self):
        return dict(fps=self.fps.currentData(), threshold=self.threshold.value(),
                    padding=self.padding.value(), action=self.action.currentText(),
                    reset=self.reset.isChecked())
