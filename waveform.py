"""A short, seekable view of the original audio around the playhead."""
from array import array

from PySide6.QtCore import QProcess, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class Waveform(QWidget):
    seek = Signal(int)
    select = Signal(int, int)
    trim_finished = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(94)
        self.setMouseTracking(True)
        self.setToolTip("Drag a gold edge to trim, drag elsewhere to select, or click to seek")
        self.timer = QTimer(self, singleShot=True, interval=130)
        self.timer.timeout.connect(self.read)
        self.worker = QProcess(self)
        self.worker.finished.connect(self.loaded)
        self.worker.errorOccurred.connect(lambda _: self.update())
        self.project = None
        self.span = 12000
        self.rate = 4000
        self.start = self.position = 0
        self.selection = (0, 0)
        self.samples = []
        self.peaks = []
        self.anchor = None
        self.trimming = False

    def open(self, project):
        self.project = project
        self.setVisible(project.audio)
        self.position = 0
        self.center(0)

    def center(self, ms):
        if not self.project or not self.project.audio:
            return
        self.length = min(self.span, self.project.duration)
        self.start = max(0, min(ms - self.length // 2, self.project.duration - self.length))
        self.samples = []
        self.peaks = []
        self.timer.start()
        self.update()

    def follow(self, ms, *, scroll=True):
        self.position = ms
        if scroll and self.project and self.project.audio and self.anchor is None:
            if not self.start <= ms <= self.start + self.length:
                self.center(ms)
        self.update()

    def read(self):
        if self.worker.state() != QProcess.NotRunning:
            self.timer.start()
            return
        self.request = (self.project.source, self.start, self.length)
        # Bound the sample buffer even for checklist ranges longer than five minutes.
        self.rate = min(4000, max(100, 1_200_000_000 // self.length))
        self.worker.start("ffmpeg", [
            "-v", "error", "-nostdin", "-ss", str(self.start / 1000),
            "-i", str(self.project.source), "-t", str(self.length / 1000),
            "-map", "0:a:0", "-ac", "1", "-ar", str(self.rate),
            "-af", "aresample=async=1:first_pts=0", "-f", "s16le", "pipe:1"])

    def loaded(self, code):
        data = bytes(self.worker.readAllStandardOutput())
        self.worker.readAllStandardError()
        if not code and self.project.audio and self.request == (
                self.project.source, self.start, self.length):
            self.samples = array("h", data)
            self.peaks = []
        self.update()

    def shutdown(self):
        self.timer.stop()
        if self.worker.state() != QProcess.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished()

    def x(self, ms):
        return 6 + round((ms - self.start) * (self.width() - 12) / self.length)

    def time_at(self, event):
        fraction = (event.position().x() - 6) / max(1, self.width() - 12)
        return self.start + round(max(0, min(1, fraction)) * self.length)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#141e2c"))
        if not self.project or not self.project.audio:
            return
        width = max(1, self.width() - 12)
        a, b = map(self.x, self.selection)
        if b > a:
            painter.fillRect(max(0, a), 0, max(0, min(b, self.width()) - max(0, a)), 74,
                             QColor("#403b32"))
        if self.samples and len(self.peaks) != width:
            step = self.length * self.rate / 1000 / width
            self.peaks = [max(map(abs, self.samples[int(i*step):int((i+1)*step)]), default=0)
                          for i in range(width)]
            maximum = max(500, max(self.peaks))
            self.peaks = [max(1, round(31 * (p / maximum)**0.65)) for p in self.peaks]
        for i, h in enumerate(self.peaks):
            painter.setPen(QColor("#ffd07a" if a <= i + 6 < b else "#72c9c0"))
            painter.drawLine(i + 6, 37-h, i + 6, 37+h)
        if not self.peaks:
            painter.setPen(QColor("#aebcd0"))
            waiting = self.timer.isActive() or self.worker.state() != QProcess.NotRunning
            painter.drawText(self.rect(), Qt.AlignCenter, "Reading audio..." if waiting else "No audio here")
        for edge in (a, b):
            if 0 <= edge <= self.width():
                painter.fillRect(edge-1, 0, 2, 74, QColor("#ffd07a"))
                painter.fillRect(edge-4, 0, 8, 8, QColor("#ffd07a"))
        painter.fillRect(self.x(self.position), 0, 2, 74, QColor("white"))
        painter.setPen(QColor("#aebcd0"))
        for i in range(5):
            ms = self.start + round(i * self.length / 4)
            label = f"{ms//60000}:{ms//1000%60:02}.{ms%1000//10:02}"
            painter.drawText(6 + round((width-80)*i/4), 90, label)

    def edge(self, event):
        x = event.position().x()
        distances = [abs(self.x(t)-x) for t in self.selection]
        return distances.index(min(distances)) if min(distances) < 8 else None

    def mousePressEvent(self, event):
        edge = self.edge(event)
        self.trimming = edge is not None
        ms = self.time_at(event)
        self.anchor = self.selection[1-edge] if edge is not None else ms
        self.seek.emit(ms)

    def mouseMoveEvent(self, event):
        if self.anchor is None:
            self.setCursor(Qt.SizeHorCursor if self.edge(event) is not None else Qt.CrossCursor)
            return
        ms = self.time_at(event)
        self.trimming = True
        self.select.emit(min(ms, self.anchor), max(ms, self.anchor))
        self.seek.emit(ms)

    def mouseReleaseEvent(self, event):
        self.anchor = None
        if self.trimming:
            self.trim_finished.emit()
