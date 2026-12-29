from dataclasses import replace
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QTime, QUrl, QProcess, Signal
from PySide6.QtGui import QColor, QPainter, QShortcut, QKeySequence
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog, QMessageBox,
    QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QTimeEdit,
    QStackedWidget, QFrame, QProgressBar, QComboBox, QCheckBox, QTabBar,
)

from filters import Filters
import speech
from editor import Edit, Project, render_args, skips
from waveform import Waveform
import captions

FORMAT = "HH:mm:ss.zzz"
COLORS = {"Mute": "#61ddc2", "Blackout": "#c1a4ff", "Skip": "#ff947a"}


def stamp(ms):
    return QTime.fromMSecsSinceStartOfDay(ms).toString(FORMAT)


def button(title, handler, style=""):
    b = QPushButton(title, objectName=style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: handler())
    b.setFocusPolicy(Qt.NoFocus)
    return b


def row(parent, *widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    parent.addLayout(layout)


class Timeline(QWidget):
    seek = Signal(int)
    select = Signal(int, int)
    duration = 1
    position = 0
    selection = (0, 0)
    edits = ()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip("Click to seek or drag across the track to select a range")

    def paintEvent(self, event):
        painter = QPainter(self)
        width = self.width() - 12

        def x(t):
            return 6 + round(width * t / self.duration)

        painter.fillRect(6, 14, width, 34, QColor("#333e50"))
        for tick in range(41):
            painter.fillRect(6 + round(tick * width / 40), 7, 1,
                             7 if tick % 5 == 0 else 3, QColor("#788699"))
        for e in self.edits:
            painter.fillRect(x(e.start), 16 + 10 * list(COLORS).index(e.action),
                             max(2, x(e.end) - x(e.start)), 9, QColor(COLORS[e.action]))
        a, b = map(x, self.selection)
        if b > a:
            painter.fillRect(a, 13, b-a, 36, QColor(255, 255, 255, 40))
            painter.setPen(QColor("#f8cf75"))
            painter.drawRect(a, 13, b-a, 36)
        painter.fillRect(x(self.position), 4, 2, 51, QColor("white"))

    def time_at(self, event):
        ratio = (event.position().x() - 6) / (self.width() - 12)
        return round(max(0, min(1, ratio)) * self.duration)

    def mousePressEvent(self, event):
        self.anchor = self.time_at(event)
        self.seek.emit(self.anchor)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            t = self.time_at(event)
            self.select.emit(min(self.anchor, t), max(self.anchor, t))
            self.seek.emit(t)


class Window(QWidget):
    project = None
    preview = None
    work = None
    scanning = False
    cuts = ()
    extracting = False

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Family Video Editor")
        self.resize(1160, 740)
        self.setAcceptDrops(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(16)
        self.open_button = button("Open MP4", self.choose)
        self.scan = button("Scan language", self.configure_scan)
        self.scan.setToolTip("Customize words and scan English dialogue locally")
        self.export = button("Export copy", self.export_copy, "primary")
        row(root, QLabel("Family Video Editor", objectName="title"), None,
            self.open_button, self.scan, self.export)
        self.body = QWidget()
        root.addWidget(self.body, 1)
        split = QHBoxLayout(self.body)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(18)
        left = QVBoxLayout()
        split.addLayout(left, 1)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget()
        self.player.setVideoOutput(self.video)
        self.screen = QStackedWidget()
        welcome = QLabel("Drop an MP4 here\n\nOr choose Open MP4 to start editing",
                         alignment=Qt.AlignCenter, objectName="welcome")
        self.screen.addWidget(welcome)
        self.screen.addWidget(self.video)
        self.black = QWidget()
        self.black.setStyleSheet("background: black;")
        self.screen.addWidget(self.black)
        left.addWidget(self.screen, 1)
        self.play = button("Play", self.toggle)
        self.clock = QLabel()
        self.back = button("Back to movie", self.original, "primary")
        self.back.hide()
        self.mode = QLabel("", objectName="accent")
        self.filtered = QCheckBox("Apply edits")
        self.filtered.setChecked(True)
        self.filtered.setFocusPolicy(Qt.NoFocus)
        self.filtered.setToolTip("Uncheck to compare with the original. Export always applies saved edits.")
        self.filtered.toggled.connect(lambda: self.apply_edits(self.track.position))
        row(left, self.play, self.clock, None, self.mode, self.filtered, self.back)
        self.track = Timeline()
        left.addWidget(self.track)
        self.undo_stack, self.redo_stack = [], []
        self.undo = button("Undo", lambda: self.restore(False))
        self.redo = button("Redo", lambda: self.restore(True))
        self.undo.setToolTip("Undo last saved change (Ctrl+Z)")
        self.redo.setToolTip("Redo (Ctrl+Y)")
        self.update_history()
        self.detail = QWidget()
        detail = QVBoxLayout(self.detail)
        detail.setContentsMargins(0, 0, 0, 0)
        self.zoom = QComboBox()
        self.zoom.addItems(["4 seconds", "12 seconds", "30 seconds", "60 seconds"])
        self.zoom.setCurrentIndex(1)
        self.zoom.currentIndexChanged.connect(self.zoom_wave)
        self.wave = Waveform()
        self.wave.seek.connect(self.seek)
        self.wave.select.connect(self.select)
        self.wave.hide()
        row(detail, self.undo, self.redo, None, QLabel("Audio detail"), self.zoom,
            button("Center", lambda: self.wave.center(self.track.position)))
        detail.addWidget(self.wave)
        self.detail.hide()
        left.addWidget(self.detail)
        self.track.seek.connect(self.seek)
        self.track.select.connect(self.select)
        self.pending_seek = None
        self.player.mediaStatusChanged.connect(self.media_status)
        self.player.positionChanged.connect(self.position)
        self.player.tracksChanged.connect(self.first_tracks)
        self.player.playbackStateChanged.connect(
            lambda _: self.play.setText("Pause" if self.player.isPlaying() else "Play"))
        self.player.errorOccurred.connect(lambda _, msg: self.status.setText(msg))

        self.panel = QFrame(objectName="panel")
        self.panel.setFixedWidth(342)
        split.addWidget(self.panel)
        right = QVBoxLayout(self.panel)
        right.setContentsMargins(16, 16, 16, 16)
        right.setSpacing(12)
        self.tabs = QTabBar()
        self.tabs.addTab("Edits")
        self.tabs.addTab("Review")
        self.tabs.currentChanged.connect(lambda: self.refresh())
        self.add = button("+ New", self.new)
        row(right, self.tabs, self.add)
        self.items = QListWidget()
        self.items.currentRowChanged.connect(self.pick)
        right.addWidget(self.items, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.PlainText)
        right.addWidget(self.hint)
        self.start, self.end = QTimeEdit(), QTimeEdit()
        for field, label in [(self.start, "Mark in    I"), (self.end, "Mark out  O")]:
            field.setDisplayFormat(FORMAT)
            field.timeChanged.connect(self.highlight)
            row(right, button(label, lambda f=field: self.mark(f)), field)
        self.action = QComboBox()
        self.action.addItems(list(COLORS))
        right.addWidget(self.action)
        self.save = button("Add edit", self.commit, "primary")
        self.remove = button("Remove", self.delete)
        row(right, self.remove, self.save)
        self.replay = button("Play without proposal", self.replay_dialogue)
        self.replay.hide()
        self.replay.setToolTip("Play from two seconds before the proposal without applying it")
        right.addWidget(self.replay)
        self.review = button("Preview saved edit", self.preview_edit)
        right.addWidget(self.review)

        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(160)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(160)
        self.cancel = button("Cancel", self.stop_render)
        row(root, self.status, self.progress, self.cancel, button("Shortcuts", self.shortcuts))
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.process.readyReadStandardOutput.connect(self.progress_update)
        self.busy(False)
        self.body.setEnabled(False)
        for key, callback in [("Space", self.toggle), ("I", lambda: self.mark(self.start)),
                              ("O", lambda: self.mark(self.end)), ("Esc", self.original)]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)

        shortcuts = {
            "Ctrl+Z": self.undo.click, "Ctrl+Y": self.redo.click,
            "Ctrl+Shift+Z": self.redo.click, "F": self.filtered.click,
            "R": self.review.click, "Return": self.save.click, "Delete": self.remove.click,
            "M": lambda: self.action.setCurrentText("Mute"),
            "B": lambda: self.action.setCurrentText("Blackout"),
            "S": lambda: self.action.setCurrentText("Skip"),
            "Ctrl+N": lambda: self.add.click() if not self.reviewing else None,
        }
        for key, callback in shortcuts.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda fn=callback, k=key: self.run_shortcut(k, fn))

    def shortcuts(self):
        self.player.pause()
        QMessageBox.information(self, "Keyboard shortcuts",
            "Space     Play / pause\n"
            "F             Toggle saved edits\n"
            "I / O        Mark start / end\n"
            "Ctrl+N    New selection in Edits\n"
            "M / B / S    Choose mute / blackout / skip\n"
            "Enter      Save or approve\n"
            "Delete    Remove or reject\n"
            "R             Preview saved edit or proposal\n"
            "Esc         Return from preview\n"
            "Ctrl+Z / Ctrl+Y    Undo / redo")

    def run_shortcut(self, key, callback):
        if self.project and not self.preview and not self.work:
            if isinstance(self.focusWidget(), QTimeEdit):
                if key == "Delete":
                    return
                self.focusWidget().interpretText()
            if self.reviewing and key in ("M", "B", "S"):
                return
            callback()

    def zoom_wave(self, index):
        self.wave.span = (4000, 12000, 30000, 60000)[index]
        self.wave.center(self.track.selection[0] if self.items.currentRow() >= 0 else self.track.position)

    def snapshot(self):
        # Project.save replaces these collections, so past versions can share edit objects.
        return (self.project.edits, self.project.pending, self.project.reviewed,
                self.tabs.currentIndex(), self.items.currentRow())

    def update_history(self):
        self.undo.setEnabled(bool(self.undo_stack))
        self.redo.setEnabled(bool(self.redo_stack))

    def save_change(self, *args):
        before = self.snapshot()
        self.project.save(*args)
        self.undo_stack.append(before)
        self.undo_stack = self.undo_stack[-100:]
        self.redo_stack.clear()
        self.update_history()

    def restore(self, redo):
        source, target = (self.redo_stack, self.undo_stack) if redo else (self.undo_stack, self.redo_stack)
        if not source:
            return
        edits, pending, reviewed, tab, row_index = source[-1]
        before = self.snapshot()
        try:
            self.project.save(edits, pending, reviewed)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot restore edits", str(exc))
            return
        target.append(before)
        source.pop()
        self.update_history()
        self.last_edit = None
        self.tabs.blockSignals(True)
        self.tabs.setTabEnabled(1, bool(pending))
        self.tabs.setCurrentIndex(tab if pending else 0)
        self.tabs.blockSignals(False)
        self.refresh(max(0, row_index))
        if not self.reviewing and 0 <= row_index < len(edits):
            self.items.setCurrentRow(row_index)
        self.status.setText("Change restored" if redo else "Change undone")

    def first_tracks(self):
        # Match FFmpeg's explicit stream selection, even if another language is default.
        if self.player.audioTracks() and self.player.activeAudioTrack() != 0:
            self.player.setActiveAudioTrack(0)
        if self.player.videoTracks() and self.player.activeVideoTrack() != 0:
            self.player.setActiveVideoTrack(0)
        if self.player.activeSubtitleTrack() != -1:
            self.player.setActiveSubtitleTrack(-1)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open movie", "", "Movies (*.mp4)")
        if path:
            self.load(Path(path))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.work and urls and urls[0].toLocalFile().lower().endswith(".mp4"):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(Path(event.mimeData().urls()[0].toLocalFile()))

    def load(self, path):
        try:
            project = Project.open(path)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            QMessageBox.warning(self, "Cannot open movie", str(exc))
            return
        self.original()
        self.pending_seek = None
        self.project = project
        self.cuts = skips(project.edits, 0, project.duration)
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.update_history()
        self.detail.show()
        self.wave.open(project)
        self.zoom.setEnabled(project.audio)
        self.filtered.setChecked(True)
        self.last_edit = None
        self.setWindowTitle(f"{path.name}  ·  Family Video Editor")
        self.body.setEnabled(True)
        self.screen.setCurrentWidget(self.video)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.track.duration = project.duration
        self.position(0)
        for field in [self.start, self.end]:
            field.setMaximumTime(QTime.fromMSecsSinceStartOfDay(project.duration))
        self.action.setCurrentIndex(0 if project.audio else 1)
        self.scan.setEnabled(project.audio)
        self.tabs.setCurrentIndex(0)
        self.refresh()
        self.status.setText(f"{path.name}   /   Edits save beside the original MP4")

    def position(self, ms):
        if self.project:
            duration = self.player.duration() if self.preview else self.project.duration
            self.clock.setText(f"{stamp(ms)}  /  {stamp(duration)}")
            if not self.preview:
                self.track.position = ms
                self.wave.follow(ms)
                self.apply_edits(ms)
                self.track.update()

    def apply_edits(self, ms):
        if not self.project:
            return
        # Rendered clips already contain the filters and use a different time origin.
        enabled = self.filtered.isChecked() and not self.preview
        active = {e.action for e in self.project.edits if enabled and e.start <= ms < e.end}
        self.audio.setMuted("Mute" in active or "Skip" in active)
        self.screen.setCurrentWidget(self.black if active & {"Blackout", "Skip"} else self.video)
        if "Skip" in active and self.player.isPlaying():
            for a, b in self.cuts:
                if a <= ms < b:
                    self.player.setPosition(b)
                    return
        if self.preview:
            label = "PREVIEW"
        elif not enabled:
            label = "ORIGINAL"
        else:
            label = " + ".join(name for action, name in
                               [("Mute", "MUTED"), ("Blackout", "BLACKOUT"), ("Skip", "SKIP")]
                               if action in active) or "FILTERED"
        self.mode.setText(label)

    def toggle(self):
        if self.project and not self.work:
            if self.player.isPlaying():
                self.player.pause()
            else:
                if self.filtered.isChecked() and not self.preview:
                    for a, b in self.cuts:
                        if a <= self.track.position < b:
                            self.seek(b)
                            break
                self.player.play()

    def media_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self.pending_seek is not None:
            ms, self.pending_seek = self.pending_seek, None
            self.player.setPosition(ms)

    def seek(self, ms):
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
            self.pending_seek = ms
            self.position(ms)
            return
        self.player.pause()
        self.player.setPosition(ms)

    def mark(self, field):
        if self.project and not self.work and not self.preview:
            field.setTime(QTime.fromMSecsSinceStartOfDay(self.player.position()))

    def highlight(self):
        self.track.selection = tuple(f.time().msecsSinceStartOfDay() for f in (self.start, self.end))
        self.wave.selection = self.track.selection
        self.wave.update()
        self.track.update()

    def select(self, a, b):
        self.start.setTime(QTime.fromMSecsSinceStartOfDay(a))
        self.end.setTime(QTime.fromMSecsSinceStartOfDay(b))

    def new(self):
        self.items.setCurrentRow(-1)
        pos = self.player.position()
        self.select(pos, min(pos + 1000, self.project.duration))
        self.pick(-1)

    @property
    def reviewing(self):
        return self.tabs.currentIndex() == 1

    def pick(self, index):
        self.remove.setEnabled(index >= 0)
        if self.reviewing:
            self.review.setEnabled(index >= 0)
            self.review.setText("Preview proposed mute")
            self.save.setText("Approve")
            if index >= 0:
                item = self.project.pending[index]
                self.hint.setText("Pending mute  /  " + item.context)
                self.select(item.start, item.end)
                self.seek(max(0, item.start - 2000))
                self.wave.center(item.start)
            return
        self.review.setEnabled(bool(self.project.edits))
        self.review.setText("Preview selected edit" if index >= 0 else "Preview last saved edit")
        self.save.setText("Update edit" if index >= 0 else "Add edit")
        if index >= 0:
            e = self.project.edits[index]
            self.select(e.start, e.end)
            self.action.setCurrentText(e.action)
            self.seek(e.start)
            self.wave.center(e.start)

    def refresh(self, index=0):
        self.items.blockSignals(True)
        self.items.clear()
        self.items.blockSignals(False)
        self.cuts = skips(self.project.edits, 0, self.project.duration)
        self.track.edits = self.project.edits
        self.apply_edits(self.track.position)
        self.track.update()
        pending = self.project.pending
        self.tabs.setTabText(0, f"Edits ({len(self.project.edits)})")
        self.tabs.setTabText(1, f"Review ({len(pending)})")
        self.tabs.setTabEnabled(1, bool(pending))
        self.export.setEnabled(bool(self.project.edits))
        self.remove.setText("Reject" if self.reviewing else "Remove")
        self.replay.setVisible(self.reviewing)
        self.action.setVisible(not self.reviewing)
        self.add.setVisible(not self.reviewing)
        if self.reviewing:
            for proposal in pending:
                item = QListWidgetItem(f"{stamp(proposal.start)}    {proposal.phrase}")
                item.setToolTip(proposal.context)
                item.setForeground(QColor("#f8cf75"))
                self.items.addItem(item)
            self.items.setCurrentRow(min(index, len(pending)-1))
        else:
            self.hint.setText("Drag on the timeline or mark during playback.")
            for e in self.project.edits:
                item = QListWidgetItem(f"{e.action}    {stamp(e.start)} \u2013 {stamp(e.end)}")
                item.setForeground(QColor(COLORS[e.action]))
                self.items.addItem(item)
            self.new()

    def decide(self, approve):
        index = self.items.currentRow()
        if index < 0:
            return
        remaining = self.project.pending.copy()
        proposal = remaining.pop(index)
        edits = self.project.edits.copy()
        if approve:
            edits.append(Edit(*self.track.selection, "Mute"))
        try:
            self.save_change(edits, remaining, self.project.reviewed | {proposal.key})
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save decision", str(exc))
            return
        if remaining:
            self.refresh(index)
        else:
            self.tabs.setCurrentIndex(0)
        self.status.setText(f"{'Approved' if approve else 'Rejected'}  /  {len(remaining)} left to review")

    def commit(self):
        if self.reviewing:
            return self.decide(True)
        return self.persist(Edit(*self.track.selection, self.action.currentText()))

    def delete(self):
        if self.reviewing:
            return self.decide(False)
        self.persist(None)

    def persist(self, edit):
        edits = self.project.edits.copy()
        index = self.items.currentRow()
        if index >= 0:
            edits.pop(index)
        if edit:
            edits.append(edit)
        try:
            self.save_change(edits)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save edit", str(exc))
            return
        self.refresh()
        self.last_edit = edit
        self.status.setText(f"Saved  ·  {self.project.file.name}")

    def replay_dialogue(self):
        self.seek(max(0, self.track.selection[0] - 2000))
        self.player.play()

    def preview_edit(self):
        index = self.items.currentRow()
        project = self.project
        if self.reviewing:
            e = Edit(*self.track.selection, "Mute")
            try:
                e.validate(project.duration, project.audio)
            except ValueError as exc:
                QMessageBox.warning(self, "Check timing", str(exc))
                return
            project = replace(project, edits=[*project.edits, e])
        else:
            e = project.edits[index]
            if index < 0 and self.last_edit in project.edits:
                e = self.last_edit
        start, end = e.start, e.end
        for a, b in self.cuts:
            if a < end and b > start:
                start, end = min(start, a), max(end, b)
        self.render(None, (max(0, start - 2000), min(project.duration, end + 2000)), project)

    def export_copy(self):
        if self.project.pending:
            answer = QMessageBox.question(
                self, "Pending suggestions",
                f"{len(self.project.pending)} suggestions still need review. "
                "Export only saved edits and leave those suggestions out?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        path, _ = QFileDialog.getSaveFileName(
            self, "Choose a new filename", str(self.project.source.with_stem(
                self.project.source.stem + " - Family")), "Movie (*.mp4)",
            options=QFileDialog.DontConfirmOverwrite)
        if path:
            target = Path(path).with_suffix(".mp4")
            if target.exists():
                QMessageBox.warning(self, "File exists", "Choose a new filename to keep existing files safe.")
                return
            self.render(target, None)

    def busy(self, active):
        self.progress.setVisible(active)
        self.cancel.setVisible(active)
        self.open_button.setEnabled(not active)
        self.scan.setEnabled(bool(not active and self.project and self.project.audio))
        self.body.setEnabled(not active)
        self.export.setEnabled(bool(not active and self.project and self.project.edits))

    def render(self, target, span, project=None):
        self.player.pause()
        try:
            self.work = TemporaryDirectory(dir=target.parent if target else None,
                                           ignore_cleanup_errors=True)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot create output", str(exc))
            return
        self.target = target
        self.clip = Path(self.work.name) / "render.mp4"
        start, end = span or (0, self.project.duration)
        self.total = end - start - sum(b-a for a, b in skips(self.project.edits, start, end))
        try:
            args = render_args(project or self.project, self.clip, span)
        except ValueError as exc:
            self.work.cleanup()
            self.work = None
            QMessageBox.warning(self, "Cannot render selection", str(exc))
            return
        self.cancelled = False
        self.progress.setValue(0)
        self.busy(True)
        self.status.setText("Exporting copy…" if target else "Rendering preview…")
        self.process.start("ffmpeg", args)

    def configure_scan(self):
        dialog = Filters(self)
        if dialog.exec():
            self.start_scan(dialog.settings, dialog.reset.isChecked())
        dialog.deleteLater()

    def start_scan(self, settings, reset=False):
        self.player.pause()
        self.settings = settings
        self.reset_review = reset
        self.cues = []
        track = settings.get("subtitles")
        if track is not None:
            self.extracting = True
            self.begin_job("Reading subtitle cues...")
            if not self.work:
                self.extracting = False
                return
            if isinstance(track, int):
                args = ["-i", str(self.project.source), "-map", f"0:{track}"]
            else:
                args = ["-f", "srt", "-i", str(track)]
            self.process.start("ffmpeg", ["-v", "error", "-nostdin", *args, "-f", "srt", "pipe:1"])
        else:
            self.scan_speech()

    def begin_job(self, label):
        try:
            self.work = TemporaryDirectory(ignore_cleanup_errors=True)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot start scan", str(exc))
            return
        self.cancelled = False
        self.progress.setRange(0, 0)
        self.busy(True)
        self.status.setText(label)

    def scan_speech(self):
        try:
            words = speech.cached_words(self.project.source)
            if words is not None:
                self.show_matches(words, "Cached transcript")
                return
        except OSError as exc:
            QMessageBox.warning(self, "Cannot start scan", str(exc))
            return
        self.begin_job("Starting local scan...")
        if not self.work:
            return
        self.scanning = True
        self.auto_device = self.settings.get("gpu", True)
        self.run_worker()

    def run_worker(self):
        self.process.start(str(Path(sys.executable).with_name("python.exe")),
                           ["-u", str(Path(speech.__file__)), str(self.project.source),
                            str(self.project.duration), "auto" if self.auto_device else "cpu"])

    def finish_subtitles(self, code, errors):
        self.extracting = False
        self.work.cleanup()
        self.work = None
        data = bytes(self.process.readAllStandardOutput())
        if self.cancelled:
            self.status.setText("Cancelled")
            return
        try:
            if code:
                raise ValueError(errors[-1200:] or self.process.errorString())
            self.cues = captions.parse(data)
            if self.settings.get("only"):
                self.show_matches([], "Subtitles")
            else:
                self.scan_speech()
        except (ValueError, OSError) as exc:
            self.status.setText("Subtitle scan failed")
            QMessageBox.warning(self, "Cannot read subtitles", str(exc))

    def show_matches(self, words, source):
        project = self.project
        reviewed = set() if self.reset_review else project.reviewed
        pending = speech.match(words, self.settings, project.duration, project.edits, reviewed)
        if self.cues:
            pending = captions.supplement(pending, self.cues, self.settings, project, reviewed)
        self.save_change(project.edits, pending, reviewed)
        self.tabs.blockSignals(True)
        self.tabs.setTabEnabled(1, bool(pending))
        self.tabs.setCurrentIndex(1 if pending else 0)
        self.tabs.blockSignals(False)
        self.refresh()
        counts = f"{len(words)} words" if words else ""
        if self.cues:
            counts += f"  {len(self.cues)} cues"
        self.status.setText(f"{source}  /  {counts}  /  {len(pending)} to review"
                            if counts else "No English speech detected. Check the first audio track.")

    def progress_update(self):
        if self.extracting:
            return
        while self.process.canReadLine():
            line = bytes(self.process.readLine())
            if self.scanning:
                if line.startswith(b"progress="):
                    self.progress.setRange(0, 100)
                    self.progress.setValue(int(line.split(b"=")[1]))
                else:
                    self.status.setText(line.decode(errors="replace").strip())
            elif line.startswith(b"out_time_us="):
                value = line.split(b"=")[1].strip()
                if value.isdigit():
                    self.progress.setValue(min(100, int(value) // (10 * self.total)))

    def stop_render(self):
        self.cancelled = True
        self.process.kill()

    def process_error(self, error):
        if error == QProcess.FailedToStart:
            self.finished(1)

    def finished(self, code):
        errors = bytes(self.process.readAllStandardError()).decode(errors="replace")
        self.busy(False)
        self.progress.setRange(0, 100)
        if self.extracting:
            self.finish_subtitles(code, errors)
            return
        if (self.scanning and self.auto_device and not self.cancelled
                and self.process.exitStatus() == QProcess.CrashExit):
            self.auto_device = False
            self.busy(True)
            self.status.setText("Speech worker stopped. Retrying on CPU...")
            self.run_worker()
            return
        scanning, self.scanning = self.scanning, False
        try:
            if self.cancelled:
                self.status.setText("Cancelled")
            elif code:
                title = "Language scan failed" if scanning else "Render failed"
                self.status.setText(title)
                QMessageBox.warning(self, title, errors[-1500:] or self.process.errorString())
            elif scanning:
                words = speech.cached_words(self.project.source)
                if words is None:
                    raise OSError("The transcript could not be read. Please scan again.")
                self.show_matches(words, "Scan complete")
            elif self.target:
                # Windows rename fails if another file appeared during the render.
                self.clip.rename(self.target)
                self.status.setText(f"Exported  ·  {self.target}")
            else:
                self.resume_at = self.track.position
                self.pending_seek = None
                self.preview, self.work = self.work, None
                self.panel.setEnabled(False)
                self.track.setEnabled(False)
                self.detail.setEnabled(False)
                self.export.setEnabled(False)
                self.back.show()
                self.scan.setEnabled(False)
                self.filtered.hide()
                self.apply_edits(0)
                self.status.setText("Preview with proposed mute and saved edits" if self.reviewing
                                    else "Preview with saved edits")
                self.player.setSource(QUrl.fromLocalFile(str(self.clip)))
                self.player.play()
        except OSError as exc:
            title = "Cannot save scan" if scanning else "Cannot finish export"
            QMessageBox.warning(self, title, str(exc))
            self.status.setText(title)
        finally:
            if self.work:
                self.work.cleanup()
                self.work = None

    def original(self):
        if self.preview:
            self.player.stop()
            self.player.setSource(QUrl.fromLocalFile(str(self.project.source)))
            self.seek(self.resume_at)
            self.preview.cleanup()
            self.preview = None
            self.panel.setEnabled(True)
            self.track.setEnabled(True)
            self.detail.setEnabled(True)
            self.export.setEnabled(bool(self.project.edits))
            self.scan.setEnabled(self.project.audio)
            self.back.hide()
            self.filtered.show()
            self.position(self.resume_at)
            self.status.setText(self.project.source.name)

    def closeEvent(self, event):
        self.wave.shutdown()
        if self.work:
            self.stop_render()
            self.process.waitForFinished()
        self.player.setSource(QUrl())
        if self.preview:
            self.preview.cleanup()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(Path(__file__).with_name("theme.qss").read_text())
    window = Window()
    window.show()
    if len(sys.argv) > 1:
        window.load(Path(sys.argv[1]).resolve())
    sys.exit(app.exec())

