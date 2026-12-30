"""Optional Scan themes dialog and original scene playback."""
import json
import sys
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTime, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout,
    QHBoxLayout, QLabel, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
    QTextBrowser, QVBoxLayout, QWidget,
)

import speech
import themes
from editor import Edit, atomic_json
from feedback import EditDialog


def stamp(ms):
    return QTime.fromMSecsSinceStartOfDay(ms).toString("HH:mm:ss.zzz")


def button(title, callback, primary=False):
    widget = QPushButton(title)
    widget.setAutoDefault(False)
    widget.clicked.connect(callback)
    if primary:
        widget.setObjectName("primary")
    return widget


def line(layout, *widgets):
    row = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            row.addStretch()
        else:
            row.addWidget(widget)
    layout.addLayout(row)


def message(text=""):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.PlainText)
    return label


class Preferences(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("Family preferences")
        layout = QVBoxLayout(self)
        layout.addWidget(message("Standard flags clear concerns. Sensitive includes subtle hints. "
                                 "Strong only limits results to the highest severity."))
        grid = QGridLayout()
        layout.addLayout(grid)
        self.fields = {}
        for i, category in enumerate(themes.CATEGORIES):
            field = QComboBox()
            field.addItems(themes.LEVELS)
            field.setCurrentText(settings["levels"][category])
            self.fields[category] = field
            grid.addWidget(QLabel(category), i // 2, i % 2 * 2)
            grid.addWidget(field, i // 2, i % 2 * 2 + 1)
        layout.addWidget(QLabel("Family instructions"))
        self.instructions = QPlainTextEdit()
        self.instructions.setPlaceholderText("For example, flag dialogue that gives away the secret about Santa.")
        self.instructions.setPlainText(settings["instructions"])
        self.instructions.setMaximumHeight(105)
        layout.addWidget(self.instructions)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class Scene(QDialog):
    def __init__(self, parent, source, finding):
        super().__init__(parent)
        self.setWindowTitle("Original scene • Edits off")
        self.resize(780, 490)
        layout = QVBoxLayout(self)
        video = QVideoWidget()
        layout.addWidget(video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setVideoOutput(video)
        self.player.setAudioOutput(self.audio)
        self.start = max(0, finding["start"] - 2000)
        self.end = finding["end"] + 2000
        self.player.positionChanged.connect(self.position)
        self.player.mediaStatusChanged.connect(self.ready)
        self.info = message("Original picture and sound")
        self.player.errorOccurred.connect(lambda error, text: self.info.setText(text))
        line(layout, self.info, None, button("Replay", self.replay), button("Close", self.accept))
        self.finished.connect(self.player.stop)
        self.player.setSource(QUrl.fromLocalFile(str(source)))

    def ready(self, status):
        if status == QMediaPlayer.LoadedMedia:
            self.replay()

    def replay(self):
        self.player.setPosition(self.start)
        self.player.play()

    def position(self, ms):
        if ms >= self.end:
            self.player.pause()


class ThemeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.editor = parent
        self.project = parent.project
        self.source = self.project.source
        self.path = self.source.with_suffix(".themes.json")
        self.masked = parent.mask_words.isChecked()
        saved = themes.read_json(themes.SETTINGS)
        if not (isinstance(saved.get("levels"), dict) and isinstance(saved.get("model"), str)
                and isinstance(saved.get("instructions"), str)):
            saved = {}
        self.settings = dict(model=saved.get("model", "qwen3:4b"),
                             levels={k: str(saved.get("levels", {}).get(k, "Standard"))
                                     for k in themes.CATEGORIES},
                             instructions=saved.get("instructions", ""))
        self.setWindowTitle("Scan themes")
        self.setObjectName("themeDialog")
        self.resize(870, 630)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.prefs = button("Family preferences", self.preferences)
        line(layout, QLabel("Parents’ guide", objectName="title"), None, self.prefs)
        self.controls = QWidget()
        config = QVBoxLayout(self.controls)
        config.setContentsMargins(0, 0, 0, 0)
        self.model = QComboBox()
        self.track = QComboBox()
        self.track.setMinimumWidth(180)
        self.track.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for name in dict.fromkeys([parent.speech_model, *speech.models.REPOS]):
            if speech.transcript_file(self.source, name).exists():
                self.track.addItem("Whisper • " + name, name)
        sidecar = self.source.with_suffix(".srt")
        if sidecar.exists():
            self.track.addItem(sidecar.name, str(sidecar))
        self.track.setPlaceholderText("No transcript")
        if self.track.count():
            self.track.setCurrentIndex(0)
        self.track.currentIndexChanged.connect(self.update_scan)
        self.run = button("Scan", self.scan, True)
        self.force = QCheckBox("Rescan")
        self.force.setToolTip("Replace the saved report and its review decisions even if settings match")
        line(config, QLabel("Dialogue"), self.track, button("Open SRT", self.srt), None,
             QLabel("Ollama"), self.model, button("Refresh", self.refresh_models), self.force, self.run)
        layout.addWidget(self.controls)
        self.status = message()
        self.status.setObjectName("accent")
        self.stop = button("Cancel scan", self.cancel)
        line(layout, self.status, self.stop)
        self.coverage = message()
        layout.addWidget(self.coverage)
        self.groups = QComboBox()
        self.groups.currentIndexChanged.connect(self.populate)
        self.reveal = QCheckBox("Reveal details")
        self.reveal.toggled.connect(self.populate)
        self.dismissed = QCheckBox("Show dismissed")
        self.dismissed.toggled.connect(self.populate)
        line(layout, self.groups, None, self.dismissed, self.reveal)
        content = QHBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.details)
        self.text = QTextBrowser(objectName="guide")
        content.addWidget(self.list, 2)
        content.addWidget(self.text, 3)
        layout.addLayout(content, 1)
        self.preview = button("Preview scene", self.play)
        self.preview.setToolTip("Play the original picture and sound without edits")
        self.create = button("Create edit", self.create_edit, True)
        self.review = button("Reviewed", lambda: self.mark("Reviewed"))
        self.dismiss = button("Dismiss", lambda: self.mark("Dismissed"))
        line(layout, self.preview, self.create, self.review, self.dismiss, None, button("Close", self.reject))
        layout.addWidget(message("Dialogue only. Silent events, tone and sarcasm can be missed. "
                                 "Preview plays original picture and sound."))
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finished_job)
        self.process.errorOccurred.connect(self.error)
        self.load_report()
        self.refresh_models()

    def preferences(self):
        dialog = Preferences(self, self.settings)
        if dialog.exec():
            settings = dict(self.settings, levels={k: v.currentText() for k, v in dialog.fields.items()},
                            instructions=dialog.instructions.toPlainText().strip())
            if self.save(themes.SETTINGS, settings):
                self.settings = settings
                self.status.setText("Preferences saved. Scan to apply them.")
        dialog.deleteLater()

    def save(self, path, data):
        try:
            atomic_json(path, data)
            return True
        except OSError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return False

    def srt(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose subtitles", str(self.source.parent), "SRT (*.srt)")
        if path:
            self.track.addItem(Path(path).name, path)
            self.track.setCurrentIndex(self.track.count()-1)

    def update_scan(self):
        self.run.setEnabled(bool(self.track.currentData() and self.model.currentText()))

    def refresh_models(self):
        self.model.clear()
        self.start(["models"])

    def scan(self):
        self.settings["model"] = self.model.currentText()
        if self.save(themes.SETTINGS, self.settings):
            args = ["scan", str(self.source), str(self.project.duration), self.track.currentData()]
            self.start(args + (["--force"] if self.force.isChecked() else []))
            self.process.write((json.dumps(self.settings) + "\n").encode())
            self.process.closeWriteChannel()

    def start(self, args):
        self.scanning = args[0] == "scan"
        self.cancelled = False
        self.status.setText("Checking local Ollama…")
        self.controls.setEnabled(False)
        self.prefs.setEnabled(not self.scanning)
        self.stop.setVisible(self.scanning)
        self.details()
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")
        self.process.start(str(python), ["-u", str(Path(themes.__file__)), *args])

    def read(self):
        while self.process.canReadLine():
            value = json.loads(bytes(self.process.readLine()))
            if isinstance(value, list):
                self.model.addItems(value)
                self.model.setCurrentText(self.settings["model"])
            else:
                self.status.setText(value)

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.status.setText("Could not start the Python worker.")
            self.finished_job(1)

    def finished_job(self, code):
        self.read()
        self.controls.setEnabled(True)
        self.prefs.setEnabled(True)
        self.stop.hide()
        self.update_scan()
        if self.cancelled:
            self.status.setText("Scan canceled.")
        elif self.scanning:
            if code == 0:
                if not self.status.text().startswith("Reused"):
                    self.status.setText("Scan complete.")
                self.force.setChecked(False)
                self.load_report()
            elif self.process.readAllStandardError():
                self.status.setText("Scan failed. Check the dialogue source and local model.")
        elif not self.model.count():
            self.status.setText("Install or start Ollama, run  ollama pull qwen3:4b  in PowerShell, then click Refresh.")
        else:
            self.status.setText("Choose dialogue and click Scan." if self.track.count()
                                else "Run Scan language first or open an SRT file.")
        self.scanning = False
        self.details()

    def cancel(self):
        self.cancelled = True
        self.process.kill()

    def done(self, result):
        if self.process.state() != QProcess.NotRunning:
            self.cancel()
            self.process.waitForFinished(2000)
        super().done(result)

    def load_report(self):
        report = themes.saved_report(self.source, self.project.duration)
        self.report = report
        self.findings = report.get("findings", [])
        self.groups.blockSignals(True)
        self.groups.clear()
        self.groups.addItem("All themes")
        for cat in sorted({f["category"] for f in self.findings}):
            self.groups.addItem(cat, cat)
        self.groups.blockSignals(False)
        if report:
            self.coverage.setText(f"Saved report   •   {report['settings']['model']}   •   "
                                  f"{Path(report['track']).name}   •   Dialogue {stamp(report['first'])} – "
                                  f"{stamp(report['last'])}   •   {report['windows']} windows   •   "
                                  f"{report['seconds']} s   •   {report['dropped']} invalid findings excluded")
            if self.findings and not report["guide"]:
                self.coverage.setText(self.coverage.text() + "\nSummary unavailable. Scene findings are saved.")
            if report["first"] > 90000 or self.project.duration - report["last"] > 180000:
                self.coverage.setText(self.coverage.text() +
                                      "\nPossible partial coverage. Check long gaps before or after the dialogue.")
        else:
            self.coverage.setText("Reports save beside the movie. A new scan replaces the previous report and decisions.")
        self.populate()

    def populate(self):
        previous = self.current() if hasattr(self, "visible") else None
        self.list.blockSignals(True)
        self.list.clear()
        cat = self.groups.currentData()
        self.visible = [f for f in self.findings if (not cat or f["category"] == cat)
                        and (self.dismissed.isChecked() or f["state"] != "Dismissed")]
        for f in self.visible:
            label = f"{stamp(f['start'])}    {f['category']}\n{f['severity']}   •   {f['state']}"
            self.list.addItem(label + ("   •   Uncertain" if f["uncertain"] else ""))
        if self.visible:
            self.list.setCurrentRow(self.visible.index(previous) if previous in self.visible else 0)
        self.list.blockSignals(False)
        self.details()

    def current(self):
        index = self.list.currentRow()
        return self.visible[index] if index >= 0 else None

    def details(self):
        f = self.current()
        for widget in (self.preview, self.create, self.review, self.dismiss):
            widget.setEnabled(bool(f and not getattr(self, "scanning", False)))
        self.dismiss.setText("Restore" if f and f["state"] == "Dismissed" else "Dismiss")
        self.review.setText("Mark new" if f and f["state"] == "Reviewed" else "Reviewed")
        if not self.report:
            self.text.setPlainText("Your local parents’ guide will appear here.\n\n"
                                   "Choose Family preferences to set sensitivity or add a specific concern. "
                                   "Findings stay separate from edits and Review.")
        elif not self.visible:
            self.text.setPlainText("No visible findings. Check dismissed items or change the filter. "
                                   "A scan can miss concerns.")
        elif not f or not self.reveal.isChecked():
            counts = Counter(x["category"] for x in self.visible)
            strong = sum(x["severity"] == "Strong" for x in self.visible)
            lines = [f"Findings   {len(self.visible)}     Themes   {len(counts)}     Strong   {strong}", ""]
            for cat, count in counts.items():
                central = self.report["guide"].get(cat, {}).get("central")
                frequency = "Recurring" if count > 1 else "Isolated"
                lines.append(f"{cat}  •  {count}  •  {frequency}" + ("  •  Central" if central else ""))
            self.text.setPlainText("\n".join(lines) + "\n\nSelect Reveal details for context and evidence.")
        elif self.masked:
            self.text.setPlainText("Mask words is on. Turn it off in the editor to read dialogue and explanations.")
        else:
            summary = self.report["guide"].get(f["category"], {}).get("summary", "")
            self.text.setPlainText(f"{f['category']}\n{summary}\n\n{stamp(f['start'])} – {stamp(f['end'])}"
                                   f"\n{f['explanation']}\n\nDialogue\n{f['dialogue']}")

    def mark(self, state):
        f = self.current()
        old = f["state"]
        f["state"] = "New" if old == state else state
        if not self.save(self.path, self.report):
            f["state"] = old
        row = self.list.currentRow()
        self.populate()
        self.list.setCurrentRow(min(row, len(self.visible)-1))

    def play(self):
        scene = Scene(self, self.source, self.current())
        scene.exec()
        scene.deleteLater()

    def create_edit(self):
        f = self.current()
        note = f["explanation"] if self.reveal.isChecked() and not self.masked else ""
        edit = Edit(f["start"], f["end"], "Mute" if self.project.audio else "Skip",
                    category=themes.CATEGORIES[f["category"]], label=f["category"], notes=note)
        dialog = EditDialog(self.editor, edit)
        dialog.setWindowTitle("Add edit")
        while dialog.exec():
            if self.editor.persist(dialog.edit, dialog.record, append=True):
                self.editor.tabs.setCurrentIndex(0)
                if f["state"] != "Reviewed":
                    self.mark("Reviewed")
                break
        dialog.deleteLater()
