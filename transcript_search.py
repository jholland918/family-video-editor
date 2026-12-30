"""Local dialogue search over timed words and subtitle cues."""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTime
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

import captions
import speech


def filter_words():
    try:
        data = json.loads(speech.SETTINGS.read_text(encoding="utf8"))
        if "profiles" in data:
            data = data["profiles"][data["active"]]
        return data["words"]
    except (OSError, ValueError, KeyError, TypeError):
        return speech.DEFAULTS["words"]


class Transcript:
    def __init__(self, words, duration, mask=None):
        self.items = []
        self.display = []
        for text, start, end in sorted(words, key=lambda row: row[1]):
            if start >= duration or end < 0:
                continue
            for match in re.finditer(r"\w+(?:['’]\w+)*[.,!?…]*", text):
                raw = match.group()
                self.items.append((speech.tokens(raw)[0], max(0, start), min(duration, end)))
                self.display.append(raw)
        if mask is not None:
            for i, j, _ in speech.occurrences(self.items, speech.families(mask)):
                for k in range(i, j):
                    word = self.display[k]
                    keep = int(k == i)
                    self.display[k] = word[:keep] + "*" * (len(word) - keep)

    def results(self, query, fuzzy=False):
        """Yield the seek time, context and whether a match is approximate."""
        terms = speech.tokens(query)
        rows = self.items
        if not terms:
            if query.strip():
                return
            i = 0
            while i < len(rows):
                j = i + 1
                while (j < len(rows) and j-i < 14 and rows[j][1] - rows[j-1][2] <= 1500
                       and rows[j][1] - rows[i][1] < 6000):
                    j += 1
                yield rows[i][1], " ".join(self.display[i:j]), False
                i = j
            return

        similar = {}
        for i in range(len(rows) - len(terms) + 1):
            approximate = False
            for offset, term in enumerate(terms):
                k = i + offset
                word, start, _ = rows[k]
                if offset and start - rows[k-1][2] > 2500:
                    break
                if term == word:
                    continue
                if not fuzzy or approximate or len(term) < 3 or abs(len(term)-len(word)) > 2:
                    break
                if (term, word) not in similar:
                    similar[term, word] = SequenceMatcher(None, term, word).ratio() >= 0.75
                if not similar[term, word]:
                    break
                approximate = True
            else:
                end = i + len(terms)
                before = " ".join(self.display[max(0, i-5):i])
                hit = " ".join(self.display[i:end])
                after = " ".join(self.display[end:end+5])
                yield rows[i][1], f"{before}  [{hit}]  {after}".strip(), approximate


class TranscriptSearch(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle("Find dialogue")
        self.setObjectName("dialogueSearch")
        self.resize(790, 530)
        self.project = editor.project
        self.mask = filter_words() if editor.mask_words.isChecked() else None
        self.transcript = None
        self.target = None
        self.position = editor.track.position
        self.cues = editor.search_cues
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        layout.addLayout(header)
        header.addWidget(QLabel("Find dialogue", objectName="title"))
        header.addStretch()
        self.tracks = QComboBox()
        self.tracks.setMinimumWidth(200)
        self.tracks.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        header.addWidget(self.tracks)
        browse = QPushButton("Open SRT")
        browse.setAutoDefault(False)
        browse.clicked.connect(self.browse)
        header.addWidget(browse)
        search = QHBoxLayout()
        layout.addLayout(search)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search for a word or part of a line")
        self.query.setClearButtonEnabled(True)
        self.query.setMaxLength(200)
        if self.mask is not None:
            self.query.setEchoMode(QLineEdit.Password)
        search.addWidget(self.query)
        self.fuzzy = QCheckBox("Similar words")
        self.fuzzy.setToolTip("Allow one similar spelling per phrase")
        search.addWidget(self.fuzzy)
        self.status = QLabel(objectName="accent")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.results, 1)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addWidget(QLabel("Click a line or press Enter to jump.   Ctrl+F returns to search."))
        footer.addStretch()
        close = QPushButton("Close")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        footer.addWidget(close)

        source = self.project.source
        for name in dict.fromkeys([editor.speech_model, *speech.models.REPOS]):
            if speech.transcript_file(source, name).is_file():
                self.tracks.addItem("Whisper • " + name, name)
        if self.cues:
            self.tracks.addItem("Last scanned subtitles", "cues")
        for suffix in (".srt", ".en.srt", ".eng.srt"):
            path = source.with_suffix(suffix)
            if path.is_file():
                self.tracks.addItem(path.name, str(path))
        previous, query, fuzzy = editor.search_state
        if previous and self.tracks.findData(previous) < 0 and Path(previous).is_file():
            self.tracks.addItem(Path(previous).name, previous)
        index = self.tracks.findData(previous)
        if index >= 0:
            self.tracks.setCurrentIndex(index)
        self.query.setText(query)
        self.fuzzy.setChecked(fuzzy)
        self.tracks.currentIndexChanged.connect(self.load)
        self.query.textChanged.connect(self.refresh)
        self.fuzzy.toggled.connect(self.refresh)
        self.results.itemClicked.connect(self.jump)
        self.results.itemActivated.connect(self.jump)
        self.query.returnPressed.connect(lambda: self.jump(self.results.currentItem()))
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.focus_search)
        self.query.installEventFilter(self)
        self.load(restore=True)
        self.focus_search()

    def focus_search(self):
        self.query.setFocus()
        self.query.selectAll()

    def eventFilter(self, widget, event):
        if widget is self.query and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            row = self.results.currentRow() + (1 if event.key() == Qt.Key_Down else -1)
            if 0 <= row < self.results.count():
                self.results.setCurrentRow(row)
            return True
        return super().eventFilter(widget, event)

    def browse(self):
        name, _ = QFileDialog.getOpenFileName(self, "Choose subtitles", str(self.project.source.parent),
                                              "Subtitles (*.srt)")
        if name:
            path = Path(name)
            index = self.tracks.findData(str(path))
            if index < 0:
                self.tracks.addItem(path.name, str(path))
                index = self.tracks.count()-1
            self.tracks.setCurrentIndex(index)
            self.focus_search()

    def load(self, *, restore=False):
        self.transcript = None
        self.results.clear()
        track = self.tracks.currentData()
        try:
            if track == "cues":
                words = self.cues
            elif track in speech.models.REPOS:
                words = speech.cached_words(self.project.source, track)
            elif track:
                words = captions.parse(Path(track).read_bytes())
            else:
                words = []
            transcript = Transcript(words or [], self.project.duration, self.mask)
            if not transcript.items:
                raise ValueError("No usable transcript. Run Scan language or open a matching SRT file.")
            self.transcript = transcript
            self.refresh(restore=restore)
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))

    def refresh(self, *, restore=False):
        if self.transcript is None:
            return
        self.results.clear()
        nearest = None
        for ms, context, approximate in self.transcript.results(self.query.text(), self.fuzzy.isChecked()):
            stamp = QTime.fromMSecsSinceStartOfDay(ms).toString("HH:mm:ss.zzz")
            label = "≈  " if approximate else ""
            item = QListWidgetItem(f"{stamp}     {label}{context}")
            item.setData(Qt.UserRole, ms)
            distance = abs(ms - self.position)
            if nearest is None or distance < nearest[0]:
                nearest = distance, self.results.count()
            self.results.addItem(item)
        count = self.results.count()
        if nearest:
            use_nearest = restore or not self.query.text().strip()
            self.results.setCurrentRow(nearest[1] if use_nearest else 0)
            self.results.scrollToItem(self.results.currentItem())
        text = "1 result" if count == 1 else f"{count} results"
        if not count:
            text = "No matches. Try fewer words or a different transcript."
        if self.mask is not None:
            text += "   •   Mask words is on"
        if self.fuzzy.isChecked():
            text += "   •   ≈ Similar spelling"
        self.status.setText(text)

    def jump(self, item):
        if item is not None:
            self.target = item.data(Qt.UserRole)
            self.accept()
