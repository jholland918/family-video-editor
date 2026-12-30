from dataclasses import replace
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, QSize, Qt, QTime, QUrl, QProcess, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap, QColor, QPainter, QShortcut, QKeySequence
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog, QMessageBox,
    QHBoxLayout, QVBoxLayout, QGridLayout, QListWidget, QListWidgetItem, QTimeEdit,
    QStackedWidget, QFrame, QProgressBar, QComboBox, QCheckBox, QTabBar, QSizePolicy, QToolTip,
    QAbstractSpinBox, QStyle,
)

from filters import Filters
from help_dialog import show_help
import speech
from editor import Edit, Project, render_args, skips, VISUAL_ACTIONS, EDIT_CATEGORIES
from visual_dialog import VisualDialog
import visual
from waveform import Waveform
from mute_loop import MuteLoop
import captions
import benchmark as bench
from feedback import EditDialog, EventDialog
from workbench import Workbench
from theme_dialog import ThemeDialog
from transcript_search import TranscriptSearch
import scenes
from scene_dialog import SceneChecklist
from scene_bar import SceneBar

PREFERENCES = Path(__file__).with_name("playback.local.ini")
MOVIE_EXTENSIONS = (".mp4", ".mkv")
FORMAT = "HH:mm:ss.zzz"
SPEEDS = (1, 2, 3, 5, 7, 10, 15, 20)
COLORS = {"Mute": "#61ddc2", "Blackout": "#c1a4ff", "Skip": "#ff947a",
          "Blur": "#78bcff", "Pixelate": "#e49ae8"}


def masked_phrase(phrase):
    first = next((i for i, char in enumerate(phrase) if char.isalpha()), None)
    return "".join(char if i == first or char == " " else "*" for i, char in enumerate(phrase))


def stamp(ms):
    return QTime.fromMSecsSinceStartOfDay(ms).toString(FORMAT)


def button(title, handler, style=""):
    b = QPushButton(title, objectName=style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: handler())
    b.setFocusPolicy(Qt.NoFocus)
    return b


def review_button(key, title, handler, style=""):
    control = button(title, handler, style)
    control.setProperty("reviewKey", True)
    shortcut = QShortcut(QKeySequence(key), control)
    shortcut.setAutoRepeat(False)
    shortcut.activated.connect(control.click)
    cap = QLabel(key, control, objectName="keycap", alignment=Qt.AlignCenter)
    cap.setAttribute(Qt.WA_TransparentForMouseEvents)
    cap.setFixedSize(22, 22)
    layout = QHBoxLayout(control)
    layout.setContentsMargins(9, 0, 0, 0)
    layout.addWidget(cap, 0, Qt.AlignLeft)
    return control


def row(parent, *widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    parent.addLayout(layout)


class Timeline(QWidget):
    scrub_started = Signal()
    seek = Signal(int)
    scrub_finished = Signal(int)
    duration = 1
    position = 0
    selection = (0, 0)
    edits = ()
    scene_window = None

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.scrubbing = False
        self.target = 0
        self.throttle = QTimer(self, interval=55, singleShot=True, timerType=Qt.PreciseTimer)
        self.throttle.timeout.connect(self.preview_target)

    def paintEvent(self, event):
        painter = QPainter(self)
        width = self.width() - 12

        def x(t):
            return 6 + round(width * t / self.duration)

        painter.fillRect(6, 14, width, 34, QColor("#333e50"))
        if self.scene_window:
            start, end = map(x, self.scene_window)
            painter.fillRect(start, 14, max(3, end - start), 34, QColor("#405b80"))
            painter.fillRect(start, 48, max(3, end - start), 3, QColor("#78bcff"))
        for tick in range(41):
            painter.fillRect(6 + round(tick * width / 40), 7, 1,
                             7 if tick % 5 == 0 else 3, QColor("#788699"))
        for e in self.edits:
            painter.fillRect(x(e.start), 16 + 10 * (0 if e.action == "Mute" else 2 if e.action == "Skip" else 1),
                             max(2, x(e.end) - x(e.start)), 9, QColor(COLORS[e.action]))
        playhead = self.target if self.scrubbing else self.position
        painter.fillRect(x(playhead), 4, 2, 51, QColor("white"))

    def time_at(self, event):
        ratio = (event.position().x() - 6) / max(1, self.width() - 12)
        return round(max(0, min(1, ratio)) * self.duration)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.scrubbing = True
            self.target = self.time_at(event)
            self.scrub_started.emit()
            self.preview_target()
            self.update()

    def mouseMoveEvent(self, event):
        ms = self.time_at(event)
        QToolTip.showText(event.globalPosition().toPoint(), stamp(ms), self)
        if self.scrubbing:
            self.target = ms
            self.update()
            if not self.throttle.isActive():
                self.throttle.start()

    def preview_target(self):
        if self.scrubbing and self.target != self.position:
            self.seek.emit(self.target)

    def mouseReleaseEvent(self, event):
        if self.scrubbing and event.button() == Qt.LeftButton:
            self.throttle.stop()
            self.target = self.time_at(event)
            self.preview_target()
            self.scrubbing = False
            self.scrub_finished.emit(self.target)
            self.update()
            QToolTip.hideText()

    def leaveEvent(self, event):
        QToolTip.hideText()


class Window(QWidget):
    project = None
    preview = None
    work = None
    scanning = False
    visual_scan = False
    shielded = False
    live_effect = None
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
        self.preferences = QSettings(str(PREFERENCES), QSettings.IniFormat, self)
        self.mask_words = QCheckBox("Mask words")
        self.mask_words.setFocusPolicy(Qt.NoFocus)
        self.mask_words.setToolTip("Show only the first letter of each phrase in Edits and Review")
        self.mask_words.setChecked(self.preferences.value("maskWords", False, type=bool))
        self.mask_words.toggled.connect(self.toggle_mask)
        self.open_button = button("Open movie", self.choose)
        self.scan = button("Scan language", self.configure_scan)
        self.scan.setToolTip("Customize words and scan English dialogue locally")
        self.visual_button = button("Scan visuals", self.configure_visual)
        self.theme_button = button("Scan themes", self.open_themes)
        self.theme_button.setToolTip("Build a local parents' guide from dialogue or subtitles")
        self.visual_button.setToolTip("Find possible nudity locally and review suggested scenes")
        self.export = button("Export copy", self.export_copy, "primary")
        self.logo = QLabel()
        self.logo.setPixmap(QIcon(str(Path(__file__).with_name("FamilyVideoEditor.png"))).pixmap(
            QSize(36, 36), self.devicePixelRatioF()))
        row(root, self.logo, QLabel("Family Video Editor", objectName="title"), None,
            self.mask_words, self.open_button, self.scan, self.visual_button, self.theme_button, self.export)
        self.scene_bar = SceneBar(self)
        root.addWidget(self.scene_bar)
        self.body = QWidget()
        root.addWidget(self.body, 1)
        split = QHBoxLayout(self.body)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(18)
        left = QVBoxLayout()
        split.addLayout(left, 1)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio_muted = False
        self.changing_source = False
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget()
        self.player.setVideoOutput(self.video)
        self.waiting_for_clear_frame = False
        self.video.videoSink().videoFrameChanged.connect(self.check_video_frame, Qt.QueuedConnection)
        self.screen = QStackedWidget()
        welcome = QLabel("Drop an MP4 or MKV here\n\nOr choose Open movie to start editing",
                         alignment=Qt.AlignCenter, objectName="welcome")
        self.screen.addWidget(welcome)
        self.screen.addWidget(self.video)
        self.black = QWidget()
        self.black.setStyleSheet("background: black;")
        self.screen.addWidget(self.black)
        self.shield = QLabel("Visual suggestion hidden\n\nPreview the edit or press Q to show the original scene.",
                             alignment=Qt.AlignCenter, objectName="welcome")
        self.screen.addWidget(self.shield)
        self.effect_view = QLabel(alignment=Qt.AlignCenter)
        self.effect_view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.effect_view.setStyleSheet("background: black;")
        self.screen.addWidget(self.effect_view)
        self.frame_timer = QTimer(self, interval=40)
        self.frame_timer.timeout.connect(self.draw_effect)
        left.addWidget(self.screen, 1)
        self.speed = 1
        self.play = button("Play", self.play_button)
        self.fast_forward = button("1\u00d7", self.cycle_speed, "fastForward")
        self.fast_forward.setCheckable(True)
        self.fast_forward.setFocusPolicy(Qt.ClickFocus)
        self.fast_forward.setIcon(self.style().standardIcon(QStyle.SP_MediaSeekForward))
        self.fast_forward.setAccessibleName("Fast forward")
        rates = ", ".join(f"{rate}\u00d7" for rate in SPEEDS[1:])
        self.fast_forward.setToolTip(f"Fast forward silently through {rates}, then normal. Use Left/Right to adjust.")
        self.clock = QLabel()
        self.back = button("Back to movie", self.original, "primary")
        self.back.hide()
        self.mode = QLabel("", objectName="accent")
        self.filtered = QCheckBox("Apply edits")
        self.filtered.setChecked(True)
        self.filtered.setFocusPolicy(Qt.NoFocus)
        self.filtered.setToolTip("Uncheck to compare with the original. Export always applies saved edits.")
        self.filtered.toggled.connect(lambda: self.apply_edits(self.track.position))
        row(left, self.play, self.fast_forward, self.clock, None, self.mode, self.filtered, self.back)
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
        for seconds in (4, 12, 30, 60):
            self.zoom.addItem(f"{seconds} seconds", seconds * 1000)
        for minutes in (2, 3, 4, 5):
            self.zoom.addItem(f"{minutes} mins", minutes * 60000)
        self.zoom.setCurrentIndex(1)
        self.zoom.currentIndexChanged.connect(self.zoom_wave)
        self.loop = MuteLoop(self)
        self.wave = Waveform()
        self.wave.trim_finished.connect(self.loop.restart)
        self.wave.seek.connect(self.seek)
        self.wave.select.connect(self.select)
        self.wave.hide()
        row(detail, self.undo, self.redo, None, self.loop, QLabel("Audio detail"), self.zoom,
            button("Center", lambda: self.wave.center(self.track.position)))
        detail.addWidget(self.wave)
        self.detail.hide()
        left.addWidget(self.detail)
        self.track.seek.connect(self.seek)
        self.track.scrub_started.connect(self.begin_scrub)
        self.track.scrub_finished.connect(self.end_scrub)
        self.pending_seek = None
        self.player.mediaStatusChanged.connect(self.media_status)
        self.player.positionChanged.connect(self.position)
        self.player.tracksChanged.connect(self.first_tracks)
        self.player.playbackStateChanged.connect(self.update_play_button)
        self.player.errorOccurred.connect(lambda _, msg: self.status.setText(msg))

        self.panel = QFrame(objectName="panel")
        self.panel.setFixedWidth(342)
        split.addWidget(self.panel)
        right = QVBoxLayout(self.panel)
        right.setContentsMargins(16, 16, 16, 16)
        right.setSpacing(12)
        self.panel.setFocusPolicy(Qt.ClickFocus)
        self.tabs = QTabBar()
        self.tabs.setFocusPolicy(Qt.StrongFocus)
        self.tabs.addTab("Edits")
        self.tabs.addTab("Review")
        self.tabs.currentChanged.connect(lambda: self.refresh())
        self.add = button("+ New edit", self.new)
        self.add.setToolTip("Pause and start a new selection at the playhead (Ctrl+N)")
        row(right, self.tabs, self.add)
        self.items = QListWidget()
        self.items.currentRowChanged.connect(self.pick)
        right.addWidget(self.items, 1)
        self.review_bar = QWidget(objectName="reviewBar")
        grid = QGridLayout(self.review_bar)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.replay = review_button("Q", "Original", self.replay_dialogue)
        self.proposed = review_button("W", "Proposed", self.play_proposal)
        self.proposed.setToolTip("Play proposed edit (W). Render a one-time preview (R).")
        self.approve = review_button("A", "Approve", self.commit, "primary")
        self.reject = review_button("D", "Reject", self.reject_suggestion)
        self.reject.setToolTip("Choose a reason or reject without feedback (D)")
        reason_key = QShortcut(QKeySequence("Shift+D"), self.reject)
        reason_key.setAutoRepeat(False)
        reason_key.activated.connect(self.reject.click)
        grid.addWidget(self.replay, 0, 0)
        grid.addWidget(self.proposed, 0, 1)
        grid.addWidget(self.approve, 1, 0)
        grid.addWidget(self.reject, 1, 1)
        right.addWidget(self.review_bar)
        self.review_bar.hide()
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.PlainText)
        right.addWidget(self.hint)
        self.start, self.end = QTimeEdit(), QTimeEdit()
        times = QGridLayout()
        times.setVerticalSpacing(4)
        self.initial_times = None
        for column, (field, label, key) in enumerate([(self.start, "Start", "I"), (self.end, "End", "O")]):
            field.setDisplayFormat(FORMAT)
            field.setAccessibleName(label)
            field.setToolTip(f"Press {key} to set the {label.lower()} to the playhead")
            field.timeChanged.connect(self.highlight)
            field.editingFinished.connect(self.finish_timing)
            times.addWidget(QLabel(f"{label}  ({key})"), 0, column)
            times.addWidget(field, 1, column)
        right.addLayout(times)
        self.action = QComboBox()
        self.action.addItems(list(COLORS))
        self.action.currentTextChanged.connect(lambda: self.loop.restart())
        # The action selector is hidden in Review, where Q and W have their own buttons.
        for key, proposed in [("Q", False), ("W", True)]:
            shortcut = QShortcut(QKeySequence(key), self.action)
            shortcut.setAutoRepeat(False)
            shortcut.setEnabled(False)
            self.loop.button.toggled.connect(shortcut.setEnabled)
            shortcut.activated.connect(lambda mode=proposed: self.loop.restart(mode))
        right.addWidget(self.action)
        self.visual_action = QComboBox()
        self.visual_action.addItems(VISUAL_ACTIONS)
        self.visual_action.hide()
        right.addWidget(self.visual_action)
        self.save = button("Add edit", self.commit, "primary")
        self.remove = button("Remove", lambda: self.persist(None))
        row(right, self.remove, self.save)
        self.review = button("Preview saved edit", self.preview_edit)
        right.addWidget(self.review)
        self.loop.button.toggled.connect(self.update_preview_button)

        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(160)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(160)
        self.cancel = button("Cancel", self.stop_render)
        self.help_button = button("Help  F1", self.open_help)
        self.benchmark = button("Workbench", self.open_workbench)
        self.benchmark.setToolTip("Create a benchmark reference or compare speech scans")
        self.checklist = button("Scene checklist", self.open_checklist)
        self.checklist.setToolTip("Paste and organize scenes to check for this movie")
        self.find_dialogue = button("Find dialogue", self.open_search)
        self.find_dialogue.setToolTip("Search the transcript or subtitles (Ctrl+F)")
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.find_dialogue.click)
        row(root, self.status, self.progress, self.cancel, self.find_dialogue, self.checklist, self.benchmark,
            button("Shortcuts", lambda: self.open_help("Keyboard shortcuts")), self.help_button)
        QShortcut(QKeySequence("F1"), self).activated.connect(self.open_help)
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

        self.speed_keys = []
        for key, direction in [("Right", 1), ("Left", -1)]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda step=direction: self.step_speed(step))
            self.speed_keys.append(shortcut)
        QApplication.instance().focusChanged.connect(self.update_speed_keys)

        shortcuts = {
            "Ctrl+Z": self.undo.click, "Ctrl+Y": self.redo.click,
            "Ctrl+Shift+Z": self.redo.click, "F": self.filtered.click,
            "R": self.preview_edit,
            "Return": lambda: (self.approve if self.reviewing else self.save).click(),
            "Delete": lambda: (self.reject if self.reviewing else self.remove).click(),
            "M": lambda: self.action.setCurrentText("Mute"),
            "B": lambda: self.action.setCurrentText("Blackout"),
            "S": lambda: self.action.setCurrentText("Skip"),
            "Ctrl+N": lambda: self.add.click() if not self.reviewing else None,
        }
        for key, callback in shortcuts.items():
            shortcut = QShortcut(QKeySequence(key), self)
            if key in ("Return", "Delete"):
                shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda fn=callback, k=key: self.run_shortcut(k, fn))

    def open_checklist(self):
        self.loop.stop()
        self.pause_playback()
        try:
            entries = scenes.load(self.project)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            QMessageBox.warning(self, "Cannot open checklist", str(exc))
            return
        dialog = SceneChecklist(self, entries)
        if self.scene_bar.entries and entries:
            dialog.table.setCurrentCell(min(self.scene_bar.index, len(entries)-1), 1)
        if dialog.exec():
            if dialog.jump_row is not None:
                self.scene_bar.begin(dialog.entries, dialog.jump_row)
            else:
                self.scene_bar.finish()
                self.status.setText(f"Saved {self.project.source.with_suffix('.scenes.json').name}")
        dialog.deleteLater()

    def open_search(self):
        self.loop.stop()
        self.pause_playback()
        dialog = TranscriptSearch(self)
        accepted = dialog.exec()
        self.search_state = (dialog.tracks.currentData(), dialog.query.text(), dialog.fuzzy.isChecked())
        if accepted and dialog.target is not None:
            self.seek(dialog.target)
            self.wave.center(dialog.target)
        dialog.deleteLater()

    def open_help(self, topic=None):
        self.loop.stop()
        if self.player.isPlaying():
            self.pause_playback()
        show_help(self, topic)

    def keyPressEvent(self, event):
        # The list and editable fields handle arrows themselves when focused.
        if (self.review_bar.isVisible() and self.review_bar.isEnabled()
                and not event.modifiers() and event.key() in (Qt.Key_Up, Qt.Key_Down)):
            step = 1 if event.key() == Qt.Key_Down else -1
            index = self.items.currentRow() + step
            if 0 <= index < self.items.count():
                self.items.setCurrentRow(index)
            self.items.setFocus()
            return
        super().keyPressEvent(event)

    def run_shortcut(self, key, callback):
        if self.project and not self.preview and not self.work:
            if key == "R" and not (self.proposed if self.reviewing else self.review).isEnabled():
                return
            if self.focusWidget() in (self.loop.gap, self.loop.context) and key in ("Return", "Delete"):
                if key == "Return":
                    self.focusWidget().interpretText()
                    self.items.setFocus()
                return
            if isinstance(self.focusWidget(), QTimeEdit):
                if key == "Delete":
                    return
                self.focusWidget().interpretText()
            if self.reviewing and key in ("M", "B", "S"):
                return
            callback()

    def zoom_wave(self, index):
        self.wave.span = self.zoom.itemData(index)
        self.wave.center(self.track.selection[0] if self.items.currentRow() >= 0 else self.track.position)

    def open_workbench(self):
        self.loop.stop()
        self.pause_playback()
        try:
            dialog = Workbench(self, self.project, self.track.selection)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, "Cannot open workbench", str(exc))
            return
        dialog.exec()
        dialog.deleteLater()

    def snapshot(self):
        # Project.save replaces these collections, so past versions can share edit objects.
        return (self.project.edits, self.project.pending, self.project.reviewed, self.project.notes,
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
        edits, pending, reviewed, notes, tab, row_index = source[-1]
        before = self.snapshot()
        try:
            self.project.save(edits, pending, reviewed, notes)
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
        patterns = " ".join(f"*{ext}" for ext in MOVIE_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(self, "Open movie", "", f"Movies ({patterns})")
        if path:
            self.load(Path(path))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.work and urls and urls[0].toLocalFile().lower().endswith(MOVIE_EXTENSIONS):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(Path(event.mimeData().urls()[0].toLocalFile()))

    def set_media_source(self, source):
        self.set_speed(1)
        # Qt can emit positionChanged while holding the audio backend lock.
        # Let the caller apply edits once the new source is ready.
        self.changing_source = True
        try:
            self.player.setSource(source)
        finally:
            self.changing_source = False

    def load(self, path):
        try:
            project = Project.open(path)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            QMessageBox.warning(self, "Cannot open movie", str(exc))
            return
        self.original()
        self.pause_playback()
        self.pending_seek = None
        self.shielded = False
        self.scene_bar.finish()
        self.project = project
        self.search_state = (None, "", False)
        self.search_cues = []
        self.speech_model = speech.MODEL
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
        self.track.duration = project.duration
        # Apply the initial mute before Qt starts loading the new audio backend.
        self.position(0)
        self.set_media_source(QUrl.fromLocalFile(str(path)))
        for field in [self.start, self.end]:
            field.setMaximumTime(QTime.fromMSecsSinceStartOfDay(project.duration))
        self.action.setCurrentIndex(0 if project.audio else 1)
        self.scan.setEnabled(project.audio)
        self.benchmark.setEnabled(True)
        self.find_dialogue.setEnabled(True)
        self.checklist.setEnabled(True)
        self.visual_button.setEnabled(True)
        self.theme_button.setEnabled(True)
        self.tabs.setCurrentIndex(0)
        self.refresh()
        self.status.setText(f"{path.name}   /   Edits save beside the original movie")

    def position(self, ms):
        if self.project and not self.changing_source:
            duration = self.player.duration() if self.preview else self.project.duration
            self.clock.setText(f"{stamp(ms)}  /  {stamp(duration)}")
            if not self.preview:
                self.track.position = ms
                self.wave.follow(ms, scroll=not self.loop.active and not self.track.scrubbing)
                self.apply_edits(ms)
                self.track.update()

    def draw_effect(self):
        frame = self.video.videoSink().videoFrame()
        if not self.live_effect or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            self.effect_view.clear()
            return
        # A small image gives a fast approximation. FFmpeg renders the precise effect.
        small = image.scaled(max(1, image.width() // 48), max(1, image.height() // 48),
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        mode = Qt.FastTransformation if self.live_effect == "Pixelate" else Qt.SmoothTransformation
        size = image.size().scaled(self.effect_view.size(), Qt.KeepAspectRatio)
        self.effect_view.setPixmap(QPixmap.fromImage(small.scaled(size, Qt.IgnoreAspectRatio, mode)))

    def check_video_frame(self):
        if self.changing_source:
            return
        if self.waiting_for_clear_frame:
            self.apply_edits(self.track.position)
        elif self.speed > 1 and self.filtered.isChecked():
            # At high speeds, short visual edits can fall between player clock updates.
            frame_ms = self.video.videoSink().videoFrame().startTime() // 1000
            if frame_ms >= self.track.position:
                self.apply_edits(frame_ms)

    def apply_edits(self, ms):
        if not self.project:
            return
        # Rendered clips already contain the filters and use a different time origin.
        looping = self.loop.active
        enabled = (self.filtered.isChecked() or (looping and self.loop.proposed)) and not self.preview
        edits = self.loop.edits if looping else self.project.edits
        active = {e.action for e in edits if enabled and e.start <= ms < e.end}
        muted = self.speed > 1 or self.track.scrubbing or "Mute" in active or "Skip" in active
        if muted != self.audio_muted:
            self.audio.setMuted(muted)
            self.audio_muted = muted
        effect = None
        if self.shielded and not self.preview:
            screen = self.shield
        elif active & {"Blackout", "Skip"}:
            screen = self.black
        elif active & {"Blur", "Pixelate"}:
            effect = "Pixelate" if "Pixelate" in active else "Blur"
            screen = self.effect_view
        else:
            screen = self.video
        # A paused seek can update the clock before replacing the previous frame.
        # Keep a protected image covered until the decoder delivers a clear one.
        if self.track.scrubbing or looping or self.speed > 1 or self.waiting_for_clear_frame:
            self.waiting_for_clear_frame = False
            if enabled and screen is self.video:
                frame_ms = self.video.videoSink().videoFrame().startTime() // 1000
                if any(e.action in VISUAL_ACTIONS and e.start <= frame_ms < e.end
                       for e in edits):
                    screen = self.black
                    self.waiting_for_clear_frame = True
        self.screen.setCurrentWidget(screen)
        if effect != self.live_effect:
            self.live_effect = effect
            self.effect_view.clear()
            if effect:
                self.frame_timer.start()
                self.draw_effect()
            else:
                self.frame_timer.stop()
        if "Skip" in active and self.player.isPlaying():
            for a, b in (self.loop.cuts if looping else self.cuts):
                if a <= ms < b:
                    self.player.setPosition(b)
                    return
        if self.preview:
            label = "PREVIEW"
        elif not enabled:
            label = "ORIGINAL"
        else:
            label = " + ".join(name for action, name in
                               [("Mute", "MUTED"), ("Blackout", "BLACKOUT"), ("Skip", "SKIP"),
                                ("Blur", "BLUR"), ("Pixelate", "PIXELATED")]
                               if action in active) or "FILTERED"
        if looping:
            source = "PROPOSED" if self.loop.proposed else "ORIGINAL"
            effect_label = f"  /  {label}" if active else ""
            label = f"LOOP  /  {source}{effect_label}"
        self.mode.setText(label)

    def update_speed_keys(self, previous, current):
        editing = isinstance(current, (QAbstractSpinBox, QComboBox, QTabBar))
        for shortcut in self.speed_keys:
            shortcut.setEnabled(not editing)

    def update_play_button(self):
        if self.speed > 1:
            self.play.setText("Play 1\u00d7")
        else:
            self.play.setText("Pause" if self.player.isPlaying() else "Play")

    def play_button(self):
        if self.speed > 1:
            self.set_speed(1)
        else:
            self.toggle()

    def pause_playback(self):
        self.player.pause()
        self.set_speed(1)

    def set_speed(self, speed):
        if self.speed == speed:
            return
        self.speed = speed
        if speed > 1:
            self.apply_edits(self.player.position())
        self.player.setPlaybackRate(speed)
        if speed == 1:
            self.apply_edits(self.player.position())
        self.fast_forward.setChecked(speed > 1)
        self.fast_forward.setText(f"{speed}\u00d7")
        self.update_play_button()

    def cycle_speed(self):
        self.step_speed(1, wrap=True)
        self.fast_forward.setChecked(self.speed > 1)

    def step_speed(self, direction, wrap=False):
        if not self.project or self.work or self.preview or self.track.scrubbing:
            return
        index = SPEEDS.index(self.speed) + direction
        if wrap:
            index %= len(SPEEDS)
        elif not 0 <= index < len(SPEEDS):
            return
        self.loop.stop()
        self.set_speed(SPEEDS[index])
        if not self.player.isPlaying():
            self.toggle()

    def toggle(self):
        if self.project and not self.work and not self.track.scrubbing:
            if self.loop.active:
                self.loop.toggle_playback()
            elif self.player.isPlaying():
                self.pause_playback()
            else:
                if self.filtered.isChecked() and not self.preview:
                    for a, b in self.cuts:
                        if a <= self.track.position < b:
                            self.player.setPosition(b)
                            break
                self.player.play()

    def media_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self.pending_seek is not None:
            ms, self.pending_seek = self.pending_seek, None
            self.player.setPosition(ms)
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            # Leave the media backend callback before resetting speed or switching sources.
            QTimer.singleShot(0, self, self.finish_playback)

    def finish_playback(self):
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
            self.set_speed(1)
            if self.preview and self.reviewing:
                self.original()

    def begin_scrub(self):
        self.resume_scrub = self.player.isPlaying()
        self.loop.stop()
        self.pause_playback()
        self.apply_edits(self.track.position)

    def end_scrub(self, ms):
        self.wave.center(ms)
        self.apply_edits(ms)
        if self.resume_scrub and ms < self.project.duration:
            self.toggle()

    def seek(self, ms):
        if self.loop.active:
            self.set_speed(1)
            self.loop.pause()
        else:
            self.pause_playback()
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
            self.pending_seek = ms
            self.position(ms)
            return
        self.player.setPosition(ms)

    def mark(self, field):
        if self.project and not self.work and not self.preview:
            field.setTime(QTime.fromMSecsSinceStartOfDay(self.player.position()))
            self.loop.restart()

    def highlight(self):
        if self.loop.active and (self.start.hasFocus() or self.end.hasFocus()):
            self.loop.pause()
        self.track.selection = tuple(f.time().msecsSinceStartOfDay() for f in (self.start, self.end))
        self.wave.selection = self.track.selection
        self.wave.update()

    def select(self, a, b):
        self.start.setTime(QTime.fromMSecsSinceStartOfDay(a))
        self.end.setTime(QTime.fromMSecsSinceStartOfDay(b))
        self.initial_times = self.track.selection

    def finish_timing(self):
        index = self.items.currentRow()
        times = self.track.selection
        if self.initial_times == times:
            return
        if not self.reviewing:
            self.initial_times = times
            self.loop.restart()
            return
        if index < 0 or index >= len(self.project.pending):
            return
        proposal = self.project.pending[index]
        self.loop.restart()
        if times == (proposal.start, proposal.end):
            self.initial_times = times
            return
        start, end = times
        if start >= end:
            self.status.setText("Timing not saved. Set End later than Start.")
            return
        pending = self.project.pending.copy()
        pending[index] = proposal.with_timing(start, end)
        try:
            self.save_change(self.project.edits, pending)
        except (OSError, ValueError) as exc:
            self.status.setText(f"Could not save timing: {exc}")
            return
        self.initial_times = times
        self.update_item(index)
        self.status.setText("Timing saved. Suggestion still pending review.")

    def new(self):
        self.pause_playback()
        pos = self.pending_seek if self.pending_seek is not None else self.player.position()
        self.reset_selection(pos)
        self.wave.center(pos)
        tip = "Drag the gold handles" if self.project.audio else "Change Start and End"
        self.status.setText(f"New edit at {stamp(self.track.selection[0])}. {tip} to adjust timing.")
        self.hint.setText("New edit. Choose an action and click Add edit to save.")

    def reset_selection(self, pos):
        if self.items.currentRow() >= 0:
            self.items.setCurrentRow(-1)
        else:
            self.pick(-1)
        if pos >= self.project.duration:
            pos = max(0, self.project.duration - 1000)
        self.select(pos, min(pos + 1000, self.project.duration))

    @property
    def reviewing(self):
        return self.tabs.currentIndex() == 1

    def pick(self, index):
        self.loop.stop()
        can_loop = not self.reviewing or (
            index >= 0 and self.project.audio and not self.project.pending[index].visual)
        self.loop.setVisible(can_loop)
        self.remove.setEnabled(index >= 0)
        if self.reviewing:
            self.review_bar.setEnabled(index >= 0)
            if index >= 0:
                item = self.project.pending[index]
                self.pause_playback()
                self.shielded = item.visual
                self.apply_edits(self.track.position)
                self.visual_action.setVisible(item.visual)
                if item.visual:
                    self.visual_action.setCurrentText(item.action)
                self.replay.setText("Show original" if item.visual else "Original")
                self.replay.setToolTip("Show or hide the original scene (Q)" if item.visual
                                       else "Play without the proposal from two seconds before it (Q)")
                self.update_review_hint(index)
                self.select(item.start, item.end)
                self.seek(max(0, item.start - 2000))
                self.wave.center(item.start)
            return
        self.hint.setText("Drag on the waveform or mark with I and O." if self.project.audio
                          else "Mark with I and O or change Start and End.")
        self.update_preview_button()
        self.save.setText("Update edit" if index >= 0 else "Add edit")
        e = self.project.edits[index] if index >= 0 else None
        if e:
            self.select(e.start, e.end)
            self.action.setCurrentText(e.action)
            self.seek(e.start)
            self.wave.center(e.start)

    def update_preview_button(self):
        if self.reviewing:
            return
        self.review.setEnabled(self.loop.active or bool(self.project.edits))
        if self.loop.active:
            self.review.setText("Render current edit   R")
        else:
            selected = self.items.currentRow() >= 0
            self.review.setText("Preview selected edit" if selected else "Preview last saved edit")

    def refresh(self, index=0):
        self.loop.stop()
        pending = self.project.pending
        index = min(index, len(pending)-1)
        self.shielded = self.reviewing and bool(pending) and pending[index].visual
        self.visual_action.hide()
        self.items.blockSignals(True)
        self.items.clear()
        self.items.blockSignals(False)
        self.cuts = skips(self.project.edits, 0, self.project.duration)
        self.track.edits = self.project.edits
        self.apply_edits(self.track.position)
        self.track.update()
        self.tabs.setTabText(0, f"Edits ({len(self.project.edits)})")
        self.tabs.setTabText(1, f"Review ({len(pending)})")
        self.tabs.setTabEnabled(1, bool(pending))
        self.export.setEnabled(bool(self.project.edits))
        self.review_bar.setVisible(self.reviewing)
        for control in (self.save, self.remove, self.review):
            control.setVisible(not self.reviewing)
        self.action.setVisible(not self.reviewing)
        self.add.setVisible(not self.reviewing)
        entries = pending if self.reviewing else self.project.edits
        for row_index in range(len(entries)):
            self.items.addItem(QListWidgetItem())
            self.update_item(row_index)
        if self.reviewing:
            self.items.setCurrentRow(index)
            self.items.setFocus()
        else:
            self.reset_selection(self.player.position())

    def toggle_mask(self, checked):
        self.preferences.setValue("maskWords", checked)
        QToolTip.hideText()
        # Relabel in place so playback, draft times and selection stay intact.
        for index in range(self.items.count()):
            self.update_item(index)
        if self.reviewing and self.items.currentRow() >= 0:
            self.update_review_hint(self.items.currentRow())

    def update_review_hint(self, index):
        prefix = "Visual" if self.project.pending[index].visual else "Pending mute"
        self.hint.setText(f"{prefix}  /  {self.items.item(index).toolTip()}")

    def update_item(self, index):
        item = self.items.item(index)
        masked = self.mask_words.isChecked()
        if self.reviewing:
            proposal = self.project.pending[index]
            hide = masked and not proposal.visual
            phrase = masked_phrase(proposal.phrase) if hide else proposal.phrase
            item.setText(f"{stamp(proposal.start)}    {phrase}")
            item.setToolTip(phrase if hide else proposal.context)
            item.setForeground(QColor("#c1a4ff" if proposal.visual else "#f8cf75"))
        else:
            edit = self.project.edits[index]
            phrase = edit.label or edit.phrase
            hide = masked and edit.category == "Language"
            if hide or (masked and not edit.label and edit.phrase):
                phrase = masked_phrase(phrase)
            times = f"{stamp(edit.start)} \u2013 {stamp(edit.end)}"
            label = f"{edit.action}    {phrase}" if phrase else edit.action
            text = f"{label}    {times}"
            if phrase and self.items.fontMetrics().horizontalAdvance(text) > self.panel.width() - 64:
                text = f"{label}\n{times}"
            item.setText(text)
            details = [edit.category, text]
            if edit.notes and not hide:
                details.append(edit.notes)
            item.setToolTip("\n".join(details))
            item.setForeground(QColor(COLORS[edit.action]))

    def proposal_edit(self):
        proposal = self.project.pending[self.items.currentRow()]
        action = self.visual_action.currentText() if proposal.visual else "Mute"
        return Edit(*self.track.selection, action, proposal.phrase if not proposal.visual else "",
                    category="Nudity" if proposal.visual else "Language")

    def proposal_note(self, kind):
        proposal = self.project.pending[self.items.currentRow()]
        a, b = self.track.selection
        changed = proposal.timing_changed((a, b))
        if kind == "Confirmed" and changed:
            kind = "Timing correction"
        # Only unchanged speech suggestions should have automatic padding stripped.
        if not proposal.visual and not changed:
            raw = proposal.key.partition(":")[0].split("-")
            if len(raw) == 2 and all(part.isdigit() for part in raw) and int(raw[0]) < int(raw[1]):
                a, b = map(int, raw)
        return bench.event(a, b, proposal.phrase, kind,
                           "Nudity" if proposal.visual else "Language", proposal.context)

    def reject_suggestion(self):
        self.loop.stop()
        self.pause_playback()
        if self.items.currentRow() < 0:
            return
        dialog = EventDialog(self, self.project, self.proposal_note("False alarm"), rejecting=True,
                             masked=self.mask_words.isChecked())
        if dialog.exec():
            self.decide(False, dialog.record)
        dialog.deleteLater()

    def decide(self, approve, note=None):
        self.loop.stop()
        index = self.items.currentRow()
        if index < 0:
            return
        remaining = self.project.pending.copy()
        proposal = remaining.pop(index)
        edits = self.project.edits.copy()
        if approve:
            note = self.proposal_note("Confirmed")
            edits.append(replace(self.proposal_edit(), feedback_id=note["id"]))
        notes = [*self.project.notes, note] if note else self.project.notes
        try:
            self.save_change(edits, remaining, self.project.reviewed | {proposal.key}, notes)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save decision", str(exc))
            return
        if remaining:
            self.refresh(index)
        else:
            self.tabs.setCurrentIndex(0)
        decision = "Rejected"
        if approve:
            decision = "Approved with timing correction" if note["kind"] == "Timing correction" else "Approved"
        self.status.setText(f"{decision}  /  {len(remaining)} left to review")

    def commit(self):
        if self.reviewing:
            return self.decide(True)
        self.loop.stop()
        index = self.items.currentRow()
        previous = self.project.edits[index] if index >= 0 else None
        note = self.project.feedback_for(previous)
        action = self.action.currentText()
        if previous:
            start, end = self.track.selection
            edit = replace(previous, start=start, end=end, action=action)
        else:
            category = self.preferences.value("lastEditCategory", "")
            if category not in EDIT_CATEGORIES:
                category = "Language" if action == "Mute" else "Nudity"
            edit = Edit(*self.track.selection, action, category=category)
        self.pause_playback()
        dialog = EditDialog(self, edit, note)
        while dialog.exec():
            if self.persist(dialog.edit, dialog.record):
                if previous is None:
                    self.preferences.setValue("lastEditCategory", dialog.edit.category)
                break
        dialog.deleteLater()

    def persist(self, edit, record=None, *, append=False):
        edits = self.project.edits.copy()
        index = -1 if append else self.items.currentRow()
        previous = edits.pop(index) if index >= 0 else None
        note = self.project.feedback_for(previous)
        notes = self.project.notes.copy()
        missed = note is not None and note["kind"] == "Missed"
        try:
            if record:
                if missed:
                    notes[notes.index(note)] = record
                else:
                    notes.append(record)
                phrase = record["phrase"] if record["category"] == "Language" else ""
                edit = replace(edit, phrase=phrase, feedback_id=record["id"])
            elif missed:
                notes.remove(note)
            elif edit and previous:
                edit = replace(edit, phrase=previous.phrase, feedback_id=previous.feedback_id)
            if edit:
                edits.append(edit)
            self.save_change(edits, None, None, notes)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save edit", str(exc))
            return False
        self.refresh()
        self.last_edit = edit
        self.status.setText("Edit and missed example saved. Review it in Workbench." if record
                            else f"Saved  \u00b7  {self.project.file.name}")
        return True

    def replay_dialogue(self):
        if self.loop.active:
            self.loop.restart(proposed=False)
            return
        if self.project.pending[self.items.currentRow()].visual:
            self.pause_playback()
            self.shielded = not self.shielded
            self.replay.setText("Show original" if self.shielded else "Hide original")
            self.apply_edits(self.track.position)
            if self.shielded:
                return
        self.seek(max(0, self.track.selection[0] - 2000))
        self.player.play()

    def play_proposal(self):
        if self.loop.active:
            self.loop.restart()
        else:
            self.preview_edit()

    def draft_preview(self, proposed=True):
        """Build temporary filters, replacing only the selected saved edit."""
        edits = self.project.edits.copy()
        if self.reviewing:
            draft = self.proposal_edit()
        else:
            index = self.items.currentRow()
            if index >= 0:
                edits.pop(index)
            draft = Edit(*self.track.selection, self.action.currentText())
        draft.validate(self.project.duration, self.project.audio)
        if proposed:
            edits.append(draft)
        return draft, edits

    def preview_span(self, edit, cuts, context=2000):
        start, end = edit.start, edit.end
        for a, b in cuts:
            if a < end and b > start:
                start, end = min(start, a), max(end, b)
        return max(0, start - context), min(self.project.duration, end + context)

    def preview_edit(self):
        use_draft = self.reviewing or self.loop.active
        self.loop.stop()
        index = self.items.currentRow()
        project = self.project
        if use_draft:
            try:
                edit, edits = self.draft_preview()
            except ValueError as exc:
                QMessageBox.warning(self, "Check timing", str(exc))
                return
            project = replace(project, edits=edits)
        else:
            edit = project.edits[index]
            if index < 0 and self.last_edit in project.edits:
                edit = self.last_edit
        cuts = skips(project.edits, 0, project.duration)
        self.render(None, self.preview_span(edit, cuts), project)

    def export_copy(self):
        self.loop.stop()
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
        self.benchmark.setEnabled(bool(not active and self.project))
        self.find_dialogue.setEnabled(bool(not active and self.project))
        self.checklist.setEnabled(bool(not active and self.project))
        self.scan.setEnabled(bool(not active and self.project and self.project.audio))
        self.visual_button.setEnabled(bool(not active and self.project))
        self.theme_button.setEnabled(bool(not active and self.project))
        self.scene_bar.setEnabled(not active)
        self.body.setEnabled(not active)
        self.export.setEnabled(bool(not active and self.project and self.project.edits))

    def render(self, target, span, project=None):
        self.pause_playback()
        try:
            self.work = TemporaryDirectory(dir=target.parent if target else None,
                                           ignore_cleanup_errors=True)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot create output", str(exc))
            return
        self.target = target
        self.rendering_draft = project is not None and project is not self.project
        self.clip = Path(self.work.name) / "render.mp4"
        start, end = span or (0, self.project.duration)
        self.total = end - start - sum(b-a for a, b in skips((project or self.project).edits, start, end))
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

    def open_themes(self):
        self.loop.stop()
        self.pause_playback()
        dialog = ThemeDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def configure_visual(self):
        self.loop.stop()
        self.pause_playback()
        dialog = VisualDialog(self)
        if dialog.exec():
            self.start_visual(dialog.settings())
        dialog.deleteLater()

    def start_visual(self, settings):
        self.loop.stop()
        self.pause_playback()
        self.visual_settings = settings
        try:
            hits = visual.cached_hits(self.project.source, settings["fps"])
            if hits is not None:
                self.show_visual(hits, "Cached visual scan")
                return
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot load visual scan", str(exc))
            return
        self.begin_job("Starting local visual scan...")
        if self.work:
            self.visual_scan = True
            self.process.start(str(Path(sys.executable).with_name("python.exe")),
                               ["-u", str(Path(visual.__file__)), str(self.project.source),
                                str(self.project.duration), str(settings["fps"])])

    def show_visual(self, hits, label):
        reviewed = self.previous_decisions(True, self.visual_settings["reset"])
        pending = visual.suggestions(hits, self.visual_settings, self.project, reviewed)
        self.replace_queue(pending, reviewed, True)
        self.status.setText(f"{label}  /  {len(pending)} visual suggestions. Brief scenes may be missed.")

    def previous_decisions(self, visuals, reset):
        return {key for key in self.project.reviewed
                if not reset or key.startswith("visual:") != visuals}

    def replace_queue(self, proposals, reviewed, visuals):
        other = [item for item in self.project.pending if item.visual != visuals]
        pending = sorted(other + proposals, key=lambda item: item.start)
        self.save_change(self.project.edits, pending, reviewed)
        self.tabs.blockSignals(True)
        self.tabs.setTabEnabled(1, bool(pending))
        self.tabs.setCurrentIndex(1 if pending else 0)
        self.tabs.blockSignals(False)
        self.refresh(pending.index(proposals[0]) if proposals else 0)

    def configure_scan(self):
        self.loop.stop()
        dialog = Filters(self)
        if dialog.exec():
            self.start_scan(dialog.settings, dialog.reset.isChecked())
        dialog.deleteLater()

    def start_scan(self, settings, reset=False):
        self.loop.stop()
        self.pause_playback()
        self.settings = settings
        self.speech_model = settings.get("model", speech.MODEL)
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
            words = speech.cached_words(self.project.source, self.speech_model)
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
                            str(self.project.duration), "auto" if self.auto_device else "cpu", self.speech_model])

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
        reviewed = self.previous_decisions(False, self.reset_review)
        pending = speech.match(words, self.settings, project.duration, project.edits, reviewed)
        if not self.settings.get("only"):
            source += f" ({self.speech_model})"
        if self.cues:
            shift = self.settings.get("shift", 0)
            if words and self.settings.get("align", True):
                shift += captions.estimate_offset(self.cues, words)
            pending = captions.supplement(pending, self.cues, self.settings, project, reviewed, words, shift)
            if shift:
                source += f" / subtitles {shift:+d} ms"
            self.search_cues = [(text, start + shift, end + shift) for text, start, end in self.cues]
        self.replace_queue(pending, reviewed, False)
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
            if self.scanning or self.visual_scan:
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
        visual_scan, self.visual_scan = self.visual_scan, False
        try:
            if self.cancelled:
                self.status.setText("Cancelled")
            elif code:
                title = "Language scan failed" if scanning else "Render failed"
                if visual_scan:
                    title = "Visual scan failed"
                self.status.setText(title)
                QMessageBox.warning(self, title, errors[-1500:] or self.process.errorString())
            elif visual_scan:
                hits = visual.cached_hits(self.project.source, self.visual_settings["fps"])
                if hits is None:
                    raise OSError("No matching visual scan data. Please scan again.")
                self.show_visual(hits, "Visual scan complete")
            elif scanning:
                words = speech.cached_words(self.project.source, self.speech_model)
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
                self.fast_forward.hide()
                self.scan.setEnabled(False)
                self.visual_button.setEnabled(False)
                self.theme_button.setEnabled(False)
                self.benchmark.setEnabled(False)
                self.find_dialogue.setEnabled(False)
                self.checklist.setEnabled(False)
                self.scene_bar.setEnabled(False)
                self.filtered.hide()
                self.apply_edits(0)
                self.status.setText("Preview with current draft and other saved edits" if self.rendering_draft
                                    else "Preview with saved edits")
                self.set_media_source(QUrl.fromLocalFile(str(self.clip)))
                self.player.play()
        except OSError as exc:
            title = "Cannot save scan" if scanning or visual_scan else "Cannot finish export"
            QMessageBox.warning(self, title, str(exc))
            self.status.setText(title)
        finally:
            if self.work:
                self.work.cleanup()
                self.work = None

    def original(self):
        self.loop.stop()
        if self.preview:
            self.player.stop()
            self.set_media_source(QUrl.fromLocalFile(str(self.project.source)))
            self.seek(self.resume_at)
            self.preview.cleanup()
            self.preview = None
            self.panel.setEnabled(True)
            self.track.setEnabled(True)
            self.detail.setEnabled(True)
            self.export.setEnabled(bool(self.project.edits))
            self.scan.setEnabled(self.project.audio)
            self.benchmark.setEnabled(True)
            self.find_dialogue.setEnabled(True)
            self.checklist.setEnabled(True)
            self.scene_bar.setEnabled(True)
            self.visual_button.setEnabled(True)
            self.theme_button.setEnabled(True)
            self.back.hide()
            self.fast_forward.show()
            self.filtered.show()
            if self.reviewing:
                self.items.setFocus()
            self.position(self.resume_at)
            self.status.setText(self.project.source.name)

    def closeEvent(self, event):
        self.loop.stop()
        self.frame_timer.stop()
        self.wave.shutdown()
        if self.work:
            self.stop_render()
            self.process.waitForFinished()
        self.set_media_source(QUrl())
        if self.preview:
            self.preview.cleanup()
        event.accept()


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        # Give the editor its own taskbar group instead of sharing pythonw's icon.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FamilyVideoEditor.Desktop")
    app = QApplication(sys.argv)
    app.setApplicationName("Family Video Editor")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("FamilyVideoEditor.ico"))))
    app.setStyle("Fusion")
    app.setStyleSheet(Path(__file__).with_name("theme.qss").read_text())
    window = Window()
    window.show()
    if len(sys.argv) > 1:
        window.load(Path(sys.argv[1]).resolve())
    sys.exit(app.exec())

