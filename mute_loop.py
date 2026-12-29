"""Live audition of a pending mute on the editor's existing movie player."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QWidget


class MuteLoop(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.player = editor.player
        self.proposed = True
        self.ending = 0
        self.button = QPushButton("Loop  L", objectName="loop")
        self.button.setCheckable(True)
        self.button.setFocusPolicy(Qt.NoFocus)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setToolTip("Loop this mute (L). Q compares the original, W plays the proposal.")
        self.button.toggled.connect(self.toggle_loop)
        shortcut = QShortcut(QKeySequence("L"), self)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(self.button.click)
        self.gap = QDoubleSpinBox()
        self.gap.setRange(0, 5)
        self.gap.setDecimals(1)
        self.gap.setSingleStep(0.1)
        self.gap.setSuffix(" s")
        self.gap.setAccessibleName("Gap between loops in seconds")
        self.gap.setKeyboardTracking(False)
        self.settings = editor.preferences
        self.gap.setValue(self.settings.value("gap", 0.5, type=float))
        self.gap.valueChanged.connect(lambda value: self.settings.setValue("gap", value))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (self.button, QLabel("Gap"), self.gap):
            layout.addWidget(widget)
        self.wait = QTimer(self, singleShot=True, timerType=Qt.PreciseTimer)
        self.wait.timeout.connect(self.repeat)
        # Check the media clock between Qt's less frequent positionChanged signals.
        self.clock = QTimer(self, interval=10, timerType=Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.hide()

    @property
    def active(self):
        return self.button.isChecked()

    def toggle_loop(self, checked):
        if checked:
            self.restart()
        else:
            self.pause()
            self.editor.apply_edits(self.player.position())

    def stop(self):
        self.button.setChecked(False)

    def pause(self):
        self.wait.stop()
        self.clock.stop()
        self.player.pause()

    def restart(self, proposed=True):
        if not self.active:
            return
        self.proposed = proposed
        self.repeat()

    def repeat(self):
        start, end = self.editor.track.selection
        if start >= end:
            self.pause()
            self.ending = 0
            self.editor.status.setText("Set End later than Start to resume looping.")
            return
        self.ending = min(end + 2000, self.editor.project.duration)
        self.editor.seek(max(0, start - 2000))
        self.play()

    def play(self):
        self.editor.apply_edits(self.player.position())
        self.clock.start()
        self.player.play()

    def toggle_playback(self):
        if self.clock.isActive() or self.wait.isActive():
            self.pause()
        elif max(0, self.editor.track.selection[0] - 2000) <= self.player.position() < self.ending:
            self.play()
        else:
            self.repeat()

    def tick(self):
        ms = self.player.position()
        if ms >= self.ending or self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
            self.pause()
            self.wait.start(round(self.gap.value() * 1000))
        elif self.player.isPlaying() and ms != self.editor.track.position:
            self.editor.apply_edits(ms)
