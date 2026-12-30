"""On-demand, in-memory previews of a scene's original video."""
from PySide6.QtCore import QProcess, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
    QToolButton, QVBoxLayout,
)

import scenes


INTERVALS = (1, 5, 10, 15, 30)
PAGE_SIZE = 12
SIZE = QSize(208, 117)


def frame_args(source, ms):
    # Seek separately for sparse samples so a page never decodes an entire long scene.
    return [
        "-nostdin", "-v", "error", "-ss", f"{ms / 1000:.3f}", "-i", str(source),
        "-map", "0:V:0", "-frames:v", "1", "-an", "-sn",
        "-vf", "scale=208:117:force_original_aspect_ratio=decrease,"
               "format=rgb24,pad=208:117:(ow-iw)/2:(oh-ih)/2,setsar=1",
        "-c:v", "png", "-f", "image2pipe", "pipe:1",
    ]


class ThumbnailBrowser(QDialog):
    def __init__(self, editor, entry):
        super().__init__(editor)
        self.setWindowTitle("Scene thumbnails")
        self.setObjectName("thumbnailBrowser")
        self.source = editor.project.source
        self.start, self.end = entry.window(editor.project.duration)
        self.target = None
        self.worker = None
        self.times = range(0)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Scene thumbnails", objectName="title")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel(f"{scenes.stamp(self.start)} – {scenes.stamp(self.end)}"))
        header.addSpacing(16)
        header.addWidget(QLabel("Sample every"))
        self.interval = QComboBox()
        for seconds in INTERVALS:
            self.interval.addItem(f"{seconds} second" + ("s" if seconds > 1 else ""), seconds)
        self.preferences = editor.preferences
        interval = self.preferences.value("thumbnailInterval", 10, type=int)
        self.interval.setCurrentIndex(INTERVALS.index(interval if interval in INTERVALS else 10))
        header.addWidget(self.interval)
        layout.addLayout(header)
        layout.addWidget(QLabel("Original video with edits off. Click a frame to jump. Press Esc to hide."))
        grid = QGridLayout()
        self.tiles = []
        for i in range(PAGE_SIZE):
            tile = QToolButton()
            tile.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            tile.setIconSize(SIZE)
            tile.setFixedSize(SIZE.width() + 12, SIZE.height() + 36)
            policy = tile.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            tile.setSizePolicy(policy)
            tile.setCursor(Qt.PointingHandCursor)
            tile.clicked.connect(lambda checked=False, index=i: self.choose(index))
            grid.addWidget(tile, i // 4, i % 4)
            self.tiles.append(tile)
        layout.addLayout(grid)
        footer = QHBoxLayout()
        self.progress = QLabel(objectName="accent")
        footer.addWidget(self.progress, 1)
        self.previous = QPushButton("Previous")
        self.page = QSpinBox()
        self.page.setAccessibleName("Thumbnail page")
        self.page.setKeyboardTracking(False)
        self.next = QPushButton("Next")
        self.previous.clicked.connect(self.page.stepDown)
        self.next.clicked.connect(self.page.stepUp)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        for widget in (self.previous, self.page, self.next, close):
            if isinstance(widget, QPushButton):
                widget.setAutoDefault(False)
            footer.addWidget(widget)
        layout.addLayout(footer)
        self.page.valueChanged.connect(self.render_page)
        self.interval.currentIndexChanged.connect(self.change_interval)
        position = editor.track.position
        self.set_interval(position if self.start <= position < self.end else self.start)

    def change_interval(self):
        self.preferences.setValue("thumbnailInterval", self.interval.currentData())
        self.set_interval(self.times[0])

    def set_interval(self, anchor):
        self.samples = range(self.start, self.end, self.interval.currentData() * 1000)
        pages = (len(self.samples) + PAGE_SIZE - 1) // PAGE_SIZE
        self.page.blockSignals(True)
        self.page.setRange(1, pages)
        self.page.setSuffix(f" of {pages}")
        self.page.setValue(1 + (anchor - self.start) // self.samples.step // PAGE_SIZE)
        self.page.blockSignals(False)
        self.render_page()

    def render_page(self):
        self.stop_worker()
        first = (self.page.value() - 1) * PAGE_SIZE
        self.times = self.samples[first:first + PAGE_SIZE]
        self.previous.setEnabled(self.page.value() > 1)
        self.next.setEnabled(self.page.value() < self.page.maximum())
        for i, tile in enumerate(self.tiles):
            tile.setVisible(i < len(self.times))
            tile.setIcon(QIcon())
            tile.setEnabled(False)
            tile.setText(scenes.stamp(self.times[i]) if i < len(self.times) else "")
        self.index = self.failures = 0
        self.worker = QProcess(self)
        self.worker.finished.connect(self.loaded)
        self.worker.errorOccurred.connect(self.error)
        self.read_next()

    def read_next(self):
        self.progress.setText(f"Loading frame {self.index+1} of {len(self.times)}…")
        self.worker.start("ffmpeg", frame_args(self.source, self.times[self.index]))

    def loaded(self, code):
        tile = self.tiles[self.index]
        pixmap = QPixmap()
        data = bytes(self.worker.readAllStandardOutput())
        self.worker.readAllStandardError()
        if code == 0 and pixmap.loadFromData(data, "PNG"):
            tile.setIcon(QIcon(pixmap))
            tile.setEnabled(True)
        else:
            self.failures += 1
            tile.setText("Unavailable\n" + tile.text())
        self.index += 1
        if self.index < len(self.times):
            self.read_next()
        elif self.failures:
            self.progress.setText(f"{self.failures} unavailable. Try a different interval.")
        else:
            self.progress.setText(f"{len(self.samples)} samples in this scene")

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.progress.setText("Cannot start FFmpeg. Check the installation.")

    def choose(self, index):
        self.target = self.times[index]
        self.accept()

    def stop_worker(self):
        if self.worker is not None:
            self.worker.finished.disconnect(self.loaded)
            self.worker.errorOccurred.disconnect(self.error)
            if self.worker.state() != QProcess.NotRunning:
                self.worker.kill()
                self.worker.waitForFinished(1500)
            self.worker.deleteLater()
            self.worker = None

    def done(self, result):
        self.stop_worker()
        super().done(result)
