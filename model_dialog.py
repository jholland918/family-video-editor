"""Manage only the four supported speech models in the app's local cache."""
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QMessageBox,
                               QPushButton, QVBoxLayout)

import speech_models as models


class ModelDialog(QDialog):
    def __init__(self, parent, selected):
        super().__init__(parent)
        self.setWindowTitle("Manage speech models")
        self.resize(470, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Local speech models", objectName="title"))
        self.listing = QListWidget()
        self.listing.addItems(list(models.REPOS))
        self.listing.setCurrentRow(list(models.REPOS).index(selected))
        layout.addWidget(self.listing)
        self.status = QLabel("Downloads need internet access. Removing a model keeps transcripts and edits.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.worker = QProcess(self)
        self.worker.finished.connect(self.complete)
        self.worker.errorOccurred.connect(self.failed)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.refresh)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.install = QPushButton("Download")
        self.remove = QPushButton("Remove")
        self.close_button = QPushButton("Close")
        for button in (self.install, self.remove, self.close_button):
            button.setAutoDefault(False)
            controls.addWidget(button)
        self.install.clicked.connect(self.download)
        self.remove.clicked.connect(self.delete)
        self.close_button.clicked.connect(self.reject)
        self.listing.currentRowChanged.connect(self.refresh)
        self.refresh()

    def selected(self):
        return list(models.REPOS)[self.listing.currentRow()]

    def refresh(self):
        busy = self.worker.state() != QProcess.NotRunning
        self.listing.setEnabled(not busy)
        for i, name in enumerate(models.REPOS):
            size = models.size_mb(name)
            ready = models.installed(name)
            state = "Installed" if ready else "Partial" if size else "Not installed"
            self.listing.item(i).setText(f"{name}     {state}     {size:,.1f} MB")
            if i == self.listing.currentRow():
                self.install.setEnabled(not ready and not busy)
                self.remove.setEnabled(size > 0 and not busy)
        self.close_button.setText("Cancel download" if busy else "Close")

    def download(self):
        self.cancelled = False
        self.status.setText(f"Downloading {self.selected()}... Large models can take several minutes.")
        self.worker.start(str(Path(sys.executable).with_name("python.exe")),
                          [str(Path(models.__file__)), self.selected()])
        self.timer.start()
        self.refresh()

    def complete(self, code):
        self.timer.stop()
        errors = bytes(self.worker.readAllStandardError()).decode(errors="replace")
        if self.cancelled:
            self.status.setText("Download cancelled.")
        elif code:
            self.status.setText("Download failed. Check your connection and retry.")
            QMessageBox.warning(self, "Download failed", errors[-900:])
        else:
            self.status.setText(f"{self.selected()} installed. Choose it in Scan language.")
        self.refresh()

    def failed(self, error):
        if error == QProcess.FailedToStart:
            self.timer.stop()
            self.status.setText(self.worker.errorString())
            self.refresh()

    def reject(self):
        if self.worker.state() != QProcess.NotRunning:
            self.cancelled = True
            self.worker.kill()
            return
        super().reject()

    def delete(self):
        name = self.selected()
        if QMessageBox.question(self, "Remove downloaded model",
                                f"Remove the local {name} files? A new scan may download them again.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                models.remove(name)
                self.status.setText(f"Removed {name}. Your transcripts are unchanged.")
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Cannot remove model", str(exc))
            self.refresh()
