"""Checklist navigation while using the main movie player."""
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QWidget

import scenes
from thumbnails import ThumbnailBrowser


class SceneBar(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.entries = []
        self.previous_zoom = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.previous = QPushButton("Previous")
        self.next = QPushButton("Next")
        self.previous.clicked.connect(lambda: self.show_scene(self.index - 1))
        self.next.clicked.connect(lambda: self.show_scene(self.index + 1))
        self.selector = QComboBox()
        self.selector.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setAccessibleName("Checklist scene")
        self.selector.activated.connect(self.show_scene)
        self.time = QLabel(objectName="accent")
        self.jump = QPushButton("Go back to scene")
        self.jump.clicked.connect(lambda: self.show_scene(self.index, returning=True))
        self.thumbnails = QPushButton("Thumbnails")
        self.thumbnails.clicked.connect(self.browse)
        self.status = QComboBox()
        self.status.setAccessibleName("Scene status")
        self.status.addItems(scenes.STATES)
        self.status.activated.connect(self.mark)
        close = QPushButton("Close")
        close.clicked.connect(self.finish)
        for widget in (self.previous, self.selector, self.next, self.time, self.jump, self.thumbnails, self.status, close):
            widget.setFocusPolicy(Qt.NoFocus)
            layout.addWidget(widget, int(widget is self.selector))
        self.hide()

    def begin(self, entries, index):
        self.entries = entries
        self.selector.clear()
        for i, entry in enumerate(entries, 1):
            self.selector.addItem(f"{i}/{len(entries)}   {entry.label}")
        if self.previous_zoom is None:
            self.previous_zoom = self.editor.zoom.currentIndex()
        self.show()
        self.show_scene(index)

    def show_scene(self, index, *, returning=False):
        self.index = index
        entry = self.entries[index]
        self.selector.setCurrentIndex(index)
        self.selector.setToolTip(entry.label)
        self.status.setCurrentText(entry.status)
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(self.entries))
        self.jump.setEnabled(entry.start is not None)
        self.thumbnails.setEnabled(entry.start is not None)
        self.thumbnails.setToolTip("Show original frames without edits" if entry.start is not None
                                   else "Add a start time to browse thumbnails")
        self.time.setText(scenes.stamp(entry.start) or "Untimed")
        if entry.end is not None:
            self.time.setText(self.time.text() + " – " + scenes.stamp(entry.end))
        editor = self.editor
        editor.loop.stop()
        editor.pause_playback()
        editor.tabs.setCurrentIndex(0)
        target = entry.start if entry.start is not None else editor.track.position
        # Detach from any saved edit before waveform drags can change its timing.
        if not returning or editor.items.currentRow() >= 0:
            editor.reset_selection(target)
        editor.track.scene_window = entry.window(editor.project.duration)
        editor.track.update()
        self.restore_zoom()
        if entry.start is None:
            editor.status.setText("No timestamp. Use Find dialogue or scrub the timeline to locate this scene.")
            return
        editor.seek(target)
        start, end = editor.track.scene_window
        if editor.project.audio:
            zoom = editor.zoom
            size = end - start
            index = next((i for i in range(zoom.count()) if zoom.itemData(i) >= size), None)
            if index is None:
                index = zoom.count()
                zoom.addItem("Scene", size)
            zoom.setCurrentIndex(index)
            editor.wave.center((start + end) // 2)
        editor.status.setText("Scene ready. Press Space to play or drag on the waveform to make an edit."
                              if editor.project.audio else "Scene ready. Press Space to play.")

    def browse(self):
        editor = self.editor
        editor.loop.stop()
        editor.pause_playback()
        dialog = ThumbnailBrowser(editor, self.entries[self.index])
        if dialog.exec() and dialog.target is not None:
            editor.seek(dialog.target)
            editor.wave.center(dialog.target)
        dialog.deleteLater()

    def mark(self, index):
        updated = self.entries.copy()
        updated[self.index] = replace(updated[self.index], status=scenes.STATES[index])
        try:
            scenes.save(self.editor.project, updated)
        except (OSError, ValueError) as exc:
            self.status.setCurrentText(self.entries[self.index].status)
            QMessageBox.warning(self, "Cannot save scene status", str(exc))
            return
        self.entries = updated

    def restore_zoom(self):
        zoom = self.editor.zoom
        zoom.setCurrentIndex(self.previous_zoom)
        temporary = zoom.findText("Scene")
        if temporary >= 0:
            zoom.removeItem(temporary)

    def finish(self):
        if self.previous_zoom is not None:
            self.restore_zoom()
            self.previous_zoom = None
        self.editor.track.scene_window = None
        self.editor.track.update()
        self.entries = []
        self.selector.clear()
        self.hide()
