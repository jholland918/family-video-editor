"""Live preview of a draft edit on the editor's existing movie player."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QWidget

from editor import skips


class MuteLoop(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.player = editor.player
        self.proposed = True
        self.starting = self.ending = 0
        self.edits = []
        self.cuts = []
        self.button = QPushButton("Loop  L", objectName="loop")
        self.button.setCheckable(True)
        self.button.setFocusPolicy(Qt.NoFocus)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setToolTip("Loop this edit (L). Q plays without it, W plays with it.")
        self.button.toggled.connect(self.toggle_loop)
        shortcut = QShortcut(QKeySequence("L"), self)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(self.button.click)
        self.settings = editor.preferences
        self.gap = self.seconds_field("gap", 0.5, 5, "Pause between loops")
        self.context = self.seconds_field("loopContext", 2.0, 30, "Time before and after the edit on each side")
        self.context.valueChanged.connect(self.change_context)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (self.button, QLabel("Gap"), self.gap, QLabel("Context"), self.context):
            layout.addWidget(widget)
        self.wait = QTimer(self, singleShot=True, timerType=Qt.PreciseTimer)
        self.wait.timeout.connect(self.repeat)
        # Check the media clock between Qt's less frequent positionChanged signals.
        self.clock = QTimer(self, interval=10, timerType=Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.hide()

    def seconds_field(self, key, default, maximum, description):
        field = QDoubleSpinBox()
        field.setRange(0, maximum)
        field.setDecimals(1)
        field.setSingleStep(0.1)
        field.setSuffix(" s")
        field.setAccessibleName(description + " in seconds")
        field.setToolTip(description + " (seconds)")
        field.setKeyboardTracking(False)
        field.setValue(self.settings.value(key, default, type=float))
        field.valueChanged.connect(lambda value: self.settings.setValue(key, value))
        return field

    def change_context(self):
        if self.active:
            playing = self.clock.isActive() or self.wait.isActive() or not self.ending
            self.restart(self.proposed, play=playing)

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

    def restart(self, proposed=True, *, play=True):
        if not self.active:
            return
        self.pause()
        try:
            draft, edits = self.editor.draft_preview(proposed)
            duration = self.editor.project.duration
            cuts = skips(edits, 0, duration)
            if cuts == [(0, duration)] and (proposed or self.editor.filtered.isChecked()):
                raise ValueError("Leave part of the movie outside the skipped ranges.")
            context = round(self.context.value() * 1000)
            if not context and any(a <= draft.start and b >= draft.end for a, b in cuts):
                raise ValueError("Increase Context above zero to hear or see the transition around a skip.")
        except ValueError as exc:
            self.ending = 0
            self.editor.status.setText(str(exc))
            return
        self.proposed = proposed
        self.edits, self.cuts = edits, cuts
        self.starting, self.ending = self.editor.preview_span(draft, cuts, context)
        if play:
            self.repeat()

    def repeat(self):
        self.editor.seek(self.starting)
        self.play()

    def play(self):
        self.editor.apply_edits(self.player.position())
        self.clock.start()
        self.player.play()

    def toggle_playback(self):
        if self.clock.isActive() or self.wait.isActive():
            self.pause()
        elif not self.ending:
            self.restart()
        elif self.starting <= self.player.position() < self.ending:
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
