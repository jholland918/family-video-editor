"""Optional benchmark tools. Editor changes and benchmark references have separate lifetimes."""
import json
import sys
from datetime import datetime
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTime, QUrl
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QKeySequence, QShortcut

import benchmark as bench
import speech_models as models
from speech import TIMINGS
from editor import atomic_json
from feedback import EventDialog, time_field
from help_dialog import show_help


def stamp(ms):
    return QTime.fromMSecsSinceStartOfDay(ms).toString("HH:mm:ss.zzz")


def button(text, handler, primary=False):
    b = QPushButton(text, objectName="primary" if primary else "")
    b.setAutoDefault(False)
    b.clicked.connect(lambda: handler())
    return b


def row(parent, *widgets):
    h = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            h.addStretch()
        else:
            h.addWidget(widget)
    parent.addLayout(h)


def table(columns):
    widget = QTableWidget(0, len(columns))
    widget.setHorizontalHeaderLabels(columns)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.verticalHeader().hide()
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    widget.horizontalHeader().setStretchLastSection(True)
    return widget


def populate(widget, rows):
    widget.setRowCount(0)
    widget.setRowCount(len(rows))
    for i, values in enumerate(rows):
        for j, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            widget.setItem(i, j, item)


def page(tabs, name):
    widget = QWidget()
    tabs.addTab(widget, name)
    return QVBoxLayout(widget)


def label(text):
    widget = QLabel(text)
    widget.setWordWrap(True)
    widget.setTextFormat(Qt.PlainText)
    return widget


def bounds(item):
    return f"{stamp(item['start'])} – {stamp(item['end'])}"


def percent(n):
    return "—" if n is None else f"{n:.1%}"


def summary(run):
    s = run["stats"]
    error = lambda edge: "—" if s[edge] is None else f"{s[edge]:.0f}"
    return (f"{s['misses']} missed   ·   {s['false_alarms']} false alarms   ·   {s['exceptions']} exceptions\n"
            f"Recall {percent(s['recall'])}   ·   Precision {percent(s['precision'])}   ·   "
            f"{s['false_per_hour']:.1f} false/hr\n"
            f"Mean |start / end error|   {error('start_mae_ms')} / {error('end_mae_ms')} ms\n"
            f"{s['uncovered_ms']} ms uncovered   ·   {s['excess_ms']} ms excess\n"
            f"Scan {run['scan_seconds']:.1f} s   ·   Review {run['review_seconds']:.1f} s")


def index_rows(run):
    result = {}
    for item in run["rows"]:
        target = item["expected"]
        key = target["id"] if target else item["found"]["key"]
        result[key] = item
    return result


def outcome(item):
    if not item:
        return "—"
    if item["status"] == "Timing":
        return f"Timing {item['start_error']:+d} / {item['end_error']:+d} ms"
    return item["status"]


class Workbench(QDialog):
    def __init__(self, parent, project, selection):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle(f"Detection Workbench  ·  {project.source.name}")
        self.resize(1080, 745)
        self.ref = (bench.read_reference(project) if bench.reference_path(project).exists()
                    else bench.new_reference(project))
        self.dirty = False
        self.runs = {}
        self.clock_start = None
        self.worker = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONUTF8", "1")
        self.worker.setProcessEnvironment(environment)
        self.worker.setProcessChannelMode(QProcess.MergedChannels)
        self.worker.readyReadStandardOutput.connect(self.log)
        self.worker.finished.connect(self.run_finished)
        self.worker.errorOccurred.connect(self.failed)
        self.audio = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.audio.setAudioOutput(self.output)
        self.audio.errorOccurred.connect(lambda _, text: self.status.setText(text))
        self.preview = QProcess(self)
        self.preview.finished.connect(self.play_ready)
        self.preview.errorOccurred.connect(lambda _: self.status.setText(self.preview.errorString()))
        self.temp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.clip_number = 0

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.setup_reference(selection)
        self.setup_results()
        self.status = label("Check imported examples before marking any range as reviewed.")
        self.status.setMinimumWidth(320)
        row(root, self.status, None, button("Help", self.help), button("Close", self.close))
        QShortcut(QKeySequence("F1"), self).activated.connect(self.help)
        self.load_runs()
        self.import_notes()
        self.draw_reference()
        self.tabs.currentChanged.connect(self.tab_changed)

    def help(self):
        show_help(self, "Detection Workbench")

    def setup_reference(self, selection):
        layout = page(self.tabs, "1   Reference")
        layout.addWidget(label("Only add intervals you checked for every target word, including misses. "
                               "Review the original audio first. Approvals alone cannot establish coverage."))
        self.start, self.end = [time_field(t, self.project.duration) for t in selection]
        row(layout, QLabel("Start"), self.start, QLabel("End"), self.end,
            button("Mark reviewed", self.mark), button("Remove range", self.unmark), None)
        boxes = QHBoxLayout()
        layout.addLayout(boxes)
        left = QVBoxLayout()
        left.addWidget(QLabel("Verified speech intervals"))
        self.ranges = QListWidget()
        self.ranges.setMaximumHeight(102)
        left.addWidget(self.ranges)
        boxes.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(QLabel("Benchmark words and phrases  ·  One per line"))
        self.words = QPlainTextEdit()
        self.words.setPlainText("\n".join(self.ref["words"]))
        self.words.setMaximumHeight(102)
        self.words.textChanged.connect(self.changed)
        right.addWidget(self.words)
        boxes.addLayout(right)
        self.coverage = label("")
        layout.addWidget(self.coverage)
        self.events = table(["Start", "End", "Category", "Decision", "Word or label", "Context"])
        self.events.cellDoubleClicked.connect(lambda i, _: self.change_event(i))
        layout.addWidget(self.events, 1)
        row(layout, button("Add event", lambda: self.change_event(-1)),
            button("Correct", lambda: self.change_event(self.events.currentRow(), existing=True)),
            button("Remove", self.remove_event), button("Import saved edit", self.import_edit),
            button("Use active word list", self.reset_words), None)
        row(layout, label("New feedback is imported here. Check its wording and exact timing before saving."),
            None, button("Save as Benchmark Reference", self.save, True))

    def changed(self):
        self.dirty = True
        self.tabs.setTabText(0, "1   Reference *")

    def reset_words(self):
        self.words.setPlainText("\n".join(bench.active_words()))

    def import_notes(self):
        imported = set(self.ref["imported"])
        new = [note for note in self.project.notes if note["id"] not in imported]
        if new:
            self.ref["events"].extend(new)
            self.ref["imported"].extend(item["id"] for item in new)
            self.changed()
            self.status.setText(f"{len(new)} new examples. Check the word and exact timing for each.")

    def draw_reference(self):
        self.ranges.clear()
        self.ranges.addItems([f"{stamp(a)} – {stamp(b)}" for a, b in self.ref["ranges"]])
        duration = bench.length(self.ref["ranges"])
        scope = "Whole movie" if duration == self.project.duration else "Partial coverage"
        self.coverage.setText(f"{scope}    {stamp(duration)} reviewed of {stamp(self.project.duration)}"
                              "    ·    Only language events inside verified intervals are scored.")
        self.ref["events"].sort(key=lambda item: item["start"])
        populate(self.events, [(stamp(e["start"]), stamp(e["end"]), e["category"], e["kind"],
                                e["phrase"], e["context"]) for e in self.ref["events"]])

    def selection(self):
        return [f.time().msecsSinceStartOfDay() for f in (self.start, self.end)]

    def mark(self):
        a, b = self.selection()
        if b <= a:
            self.status.setText("Set an end time after the start.")
            return
        self.ref["ranges"] = bench.union([*self.ref["ranges"], [a, b]])
        self.changed()
        self.draw_reference()

    def unmark(self):
        i = self.ranges.currentRow()
        if i >= 0:
            self.ref["ranges"].pop(i)
            self.changed()
            self.draw_reference()

    def change_event(self, index, existing=False, seed=None):
        if index < 0 and existing:
            return
        events = self.ref["events"]
        item = events[index] if index >= 0 else seed or bench.event(*self.selection(), "")
        dialog = EventDialog(self, self.project, item)
        if dialog.exec():
            if index < 0:
                events.append(dialog.record)
            else:
                events[index] = dialog.record
            self.changed()
            self.draw_reference()
            self.events.selectRow(events.index(dialog.record))
        dialog.deleteLater()

    def remove_event(self):
        i = self.events.currentRow()
        if i >= 0:
            self.ref["events"].pop(i)
            self.changed()
            self.draw_reference()

    def import_edit(self):
        edits = self.project.edits
        if not edits:
            self.status.setText("No saved edits to import.")
            return
        names = [f"{i+1}.  {e.action}   {stamp(e.start)} – {stamp(e.end)}" for i, e in enumerate(edits)]
        choice, ok = QInputDialog.getItem(self, "Import a saved edit", "Check its exact boundaries",
                                         names, 0, False)
        if ok:
            e = edits[names.index(choice)]
            category = e.category or ("Language" if e.action == "Mute" else "Other")
            phrase = e.phrase if category == "Language" else e.label
            self.change_event(-1, seed=bench.event(e.start, e.end, phrase,
                                                   category=category, context=e.notes))

    def save(self):
        self.ref["words"] = [w.strip() for w in self.words.toPlainText().splitlines() if w.strip()]
        try:
            self.ref = bench.save_reference(self.project, self.ref)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Cannot save reference", str(exc))
            return False
        self.dirty = False
        self.tabs.setTabText(0, "1   Reference")
        self.status.setText("Saved benchmark reference. Movie edits are unchanged.")
        self.compare()
        return True

    def setup_results(self):
        layout = page(self.tabs, "2   Run and compare")
        self.pads = [QSpinBox(), QSpinBox()]
        for field in self.pads:
            field.setRange(0, 2000)
            field.setSuffix(" ms")
            field.setSingleStep(25)
        self.pads[1].setValue(100)
        self.run_button = button("Run benchmark", self.run, True)
        self.cancel = button("Cancel run", self.stop)
        self.cancel.hide()
        self.models, self.timing = [], []
        config = QHBoxLayout()
        layout.addLayout(config)
        for side, pad in zip("AB", self.pads):
            model = QComboBox()
            model.addItems(list(models.REPOS))
            self.models.append(model)
            timing = QComboBox()
            for key, text in TIMINGS.items():
                timing.addItem(text, key)
            timing.setToolTip("Limit stops at adjacent words. Favor ending puts 25% before and 75% after.")
            self.timing.append(timing)
            for widget in (QLabel(side), model, pad, timing):
                config.addWidget(widget)
        config.addWidget(self.run_button)
        config.addWidget(self.cancel)
        self.scope = label("")
        self.scope.setObjectName("accent")
        layout.addWidget(self.scope)
        cards = QHBoxLayout()
        layout.addLayout(cards)
        self.pickers, self.summaries = [], []
        for side in ("A", "B"):
            col = QVBoxLayout()
            cards.addLayout(col, 1)
            picker = QComboBox()
            picker.setMinimumWidth(235)
            picker.currentIndexChanged.connect(self.compare)
            self.pickers.append(picker)
            line = QHBoxLayout()
            line.addWidget(QLabel(side, objectName="accent"))
            line.addWidget(picker, 1)
            col.addLayout(line)
            summary_label = label("")
            self.summaries.append(summary_label)
            col.addWidget(summary_label)
        self.diffs = QCheckBox("Differences only")
        self.diffs.toggled.connect(self.compare)
        self.side = QComboBox()
        self.side.addItems(["Run A", "Run B"])
        self.timer_button = button("Start review timer", self.timer_clicked)
        row(layout, self.diffs, None, self.side, self.timer_button, button("Record listening note", self.observe))
        self.results = table(["Time", "Word", "Run A", "Run B", "Listening notes"])
        self.results.currentCellChanged.connect(lambda *_: self.describe())
        layout.addWidget(self.results, 1)
        self.description = label("")
        self.description.setMaximumHeight(80)
        layout.addWidget(self.description)
        row(layout, button("Play original", lambda: self.listen(None)),
            button("Play A", lambda: self.listen(0)), button("Play B", lambda: self.listen(1)),
            button("Stop", self.stop_audio), None, button("Correct reference", self.correct),
            button("Jump to editor", self.jump))

    def tab_changed(self, index):
        if not index:
            self.end_timer()
            self.stop_audio()
        else:
            self.compare()

    def run(self):
        if self.dirty or not bench.reference_path(self.project).exists():
            self.status.setText("Save the reference before starting a run.")
            self.tabs.setCurrentIndex(0)
            return
        if not self.ref["ranges"] or not self.project.audio:
            self.status.setText("Choose a movie with audio and mark a reviewed range in Reference.")
            return
        names = [model.currentText() for model in self.models]
        if len({(n, p.value(), t.currentData()) for n, p, t in zip(names, self.pads, self.timing)}) == 1:
            self.status.setText("Change the model, padding or timing in one column to compare two settings.")
            return
        missing = list(dict.fromkeys(n for n in names if not models.installed(n)))
        if missing and QMessageBox.question(self, "Download speech models",
                f"Download {', '.join(missing)} for the CPU benchmark? This can use several GB.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.end_timer()
        self.stop_audio()
        self.running(True)
        self.cancelled = False
        self.status.setText("Starting benchmark...")
        args = ["-u", str(Path(bench.__file__)), str(self.project.source)]
        for name, pad, timing in zip(names, self.pads, self.timing):
            args.extend(["--case", name, str(pad.value()), timing.currentData()])
        self.worker.start(str(Path(sys.executable).with_name("python.exe")), args)

    def running(self, busy):
        self.tabs.setTabEnabled(0, not busy)
        self.run_button.setEnabled(not busy)
        self.cancel.setVisible(busy)
        for field in self.pads + self.models + self.timing:
            field.setEnabled(not busy)

    def log(self):
        data = bytes(self.worker.readAllStandardOutput()).decode(errors="replace").strip()
        if data:
            if self.worker.state() != QProcess.NotRunning:
                self.status.setText(data.splitlines()[-1][-220:])

    def stop(self):
        self.cancelled = True
        self.worker.kill()

    def failed(self, error):
        if error == QProcess.FailedToStart:
            self.running(False)
            self.status.setText(self.worker.errorString())

    def run_finished(self, code):
        self.running(False)
        if self.cancelled:
            self.status.setText("Benchmark cancelled.")
        elif not code:
            self.load_runs()
            self.status.setText("Benchmark saved. Each distinct model ran once on the same reviewed intervals.")
        else:
            self.status.setText("Benchmark failed. " + self.status.text())

    def load_runs(self):
        self.end_timer()
        self.runs.clear()
        for path in bench.results_dir(self.project).glob("*.json"):
            try:
                run = json.loads(path.read_text(encoding="utf8"))
                if run["version"] == 1 and run["reference"]["source"] == self.ref["source"]:
                    self.runs[path] = run
            except (OSError, ValueError, KeyError, TypeError):
                continue
        paths = sorted(self.runs, key=lambda p: self.runs[p]["created"], reverse=True)
        for i, picker in enumerate(self.pickers):
            picker.blockSignals(True)
            picker.clear()
            for path in paths:
                run = self.runs[path]
                date = datetime.fromisoformat(run["created"]).astimezone().strftime("%b %d %H:%M:%S")
                mode = run["settings"].get("timing", "fixed")
                picker.addItem(f"{run['model']}   /   {run['settings']['padding']} ms {mode}   /   {date}", path)
            if paths:
                paired = len(paths) > 1 and self.runs[paths[0]]["batch"] == self.runs[paths[1]]["batch"]
                picker.setCurrentIndex(1-i if paired else min(i, len(paths)-1))
            picker.blockSignals(False)
        self.compare()

    def compare(self):
        self.end_timer()
        self.entries = []
        self.stop_audio()
        self.results.setRowCount(0)
        self.description.setText("")
        if not self.runs:
            self.scope.setText("Compare CPU models or timing strategies on the same reviewed audio. Zero adds no extra silence."
                               if self.ref["ranges"] and not self.dirty else
                               "Save verified speech intervals in Reference, then run a benchmark.")
            return
        self.pair = [self.runs[p.currentData()] for p in self.pickers]
        for label_widget, run in zip(self.summaries, self.pair):
            label_widget.setText(summary(run))
            label_widget.setToolTip(f"{run['model']}  ·  {run['device']}  ·  {run['hardware']}\n"
                                     + str(run["packages"]))
        a, b = self.pair
        if a["reference"]["revision"] != b["reference"]["revision"]:
            self.scope.setText("Different references. Choose two runs with the same reference to compare events.")
            return
        s = a["stats"]
        coverage = "Whole movie" if s["full_movie"] else "Partial coverage"
        old = a["reference"]["revision"] != self.ref["revision"] or self.dirty
        self.scope.setText(f"{coverage}  ·  {stamp(s['verified_ms'])} verified  ·  "
                           "Timing columns show start / end differences from reference."
                           + ("  Historical reference." if old else ""))
        left, right = index_rows(a), index_rows(b)
        def start(key):
            item = left.get(key) or right[key]
            return (item["expected"] or item["found"])["start"]
        rows = []
        for key in sorted(left.keys() | right.keys(), key=lambda k: (start(k), k)):
            pair = [left.get(key), right.get(key)]
            if self.diffs.isChecked() and pair[0] == pair[1]:
                continue
            item = pair[0] or pair[1]
            anchor = item["expected"] or item["found"]
            self.entries.append((key, anchor, pair))
            notes = "  /  ".join(f"{name} {run['observations'][key]}" for name, run in
                                zip("AB", self.pair) if key in run["observations"])
            rows.append([stamp(anchor["start"]), anchor["phrase"], *map(outcome, pair), notes])
        populate(self.results, rows)
        if rows:
            self.results.selectRow(0)
        else:
            self.description.setText("No differences." if self.diffs.isChecked() else "No events to review.")

    def selected(self):
        i = self.results.currentRow()
        return self.entries[i] if 0 <= i < len(self.entries) else None

    def describe(self):
        self.stop_audio()
        if self.selected():
            _, anchor, pair = self.selected()
            times = [bounds(item["found"]) if item and item["found"] else "—" for item in pair]
            self.description.setText(f"Selected {bounds(anchor)}    A {times[0]}    B {times[1]}\n"
                                     + anchor.get("context", ""))

    def correct(self):
        if not self.selected() or self.worker.state() != QProcess.NotRunning:
            return
        if self.pair[0]["reference"]["revision"] != self.ref["revision"]:
            self.status.setText("This result uses an older reference. Edit the current reference directly.")
            return
        key, anchor, _ = self.selected()
        i = next((i for i, event in enumerate(self.ref["events"]) if event["id"] == key), -1)
        seed = bench.event(anchor["start"], anchor["end"], anchor["phrase"],
                           context=anchor["context"])
        self.tabs.setCurrentIndex(0)
        self.change_event(i, seed=seed)

    def jump(self):
        if self.selected():
            _, item, _ = self.selected()
            if self.close():
                editor = self.parent()
                editor.tabs.setCurrentIndex(0)
                editor.new()
                editor.seek(max(0, item["start"]-2000))
                editor.select(item["start"], item["end"])
                editor.wave.center(item["start"])

    def timer_clicked(self):
        if self.clock_start is not None:
            self.end_timer()
        elif self.runs:
            self.timed_path = self.pickers[self.side.currentIndex()].currentData()
            self.clock_start = time.monotonic()
            self.timer_button.setText("Pause timer")
            self.side.setEnabled(False)

    def end_timer(self):
        if self.clock_start is None:
            return
        path = self.timed_path
        self.runs[path]["review_seconds"] += time.monotonic() - self.clock_start
        self.clock_start = None
        self.timer_button.setText("Start review timer")
        self.side.setEnabled(True)
        self.write_run(path)
        for picker, view in zip(self.pickers, self.summaries):
            if picker.currentData() == path:
                view.setText(summary(self.runs[path]))

    def write_run(self, path):
        try:
            atomic_json(path, self.runs[path])
        except OSError as exc:
            QMessageBox.warning(self, "Could not save review", str(exc))

    def observe(self):
        if not self.selected():
            return
        i = self.results.currentRow()
        key = self.selected()[0]
        path = self.pickers[self.side.currentIndex()].currentData()
        notes = self.runs[path]["observations"]
        text, ok = QInputDialog.getText(self, "Listening note", "Record leakage or lost dialogue",
                                        text=notes.get(key, ""))
        if ok:
            notes[key] = text.strip()
            self.write_run(path)
            self.compare()
            self.results.selectRow(i)

    def stop_audio(self):
        if self.preview.state() != QProcess.NotRunning:
            self.preview.kill()
            self.preview.waitForFinished()
        self.audio.stop()
        self.audio.setSource(QUrl())

    def listen(self, side):
        if not self.selected():
            return
        self.stop_audio()
        _, anchor, _ = self.selected()
        start = max(0, anchor["start"]-1500)
        end = min(self.project.duration, anchor["end"]+1500)
        self.clip_number += 1
        self.clip = Path(self.temp.name) / f"{self.clip_number}.wav"
        args = ["-nostdin", "-v", "error", "-ss", str(start/1000), "-i", str(self.project.source),
                "-map", "0:a:0", "-t", str((end-start)/1000)]
        if side is not None:
            found = [r["found"] for r in self.pair[side]["rows"] if r["found"]
                     and r["status"] != "Exception"]
            condition = "+".join(
                f"gte(t,{(e['start']-start)/1000})*lt(t,{(e['end']-start)/1000})"
                for e in found if e["start"] < end and e["end"] > start)
            if condition:
                args += ["-af", f"volume=0:enable='{condition}'"]
        self.preview.start("ffmpeg", args + ["-ac", "2", str(self.clip)])
        self.status.setText("Playing original audio" if side is None else f"Playing run {'AB'[side]}")

    def play_ready(self, code):
        if code == 0:
            self.audio.setSource(QUrl.fromLocalFile(str(self.clip)))
            self.audio.play()
        elif self.preview.exitStatus() != QProcess.CrashExit:
            self.status.setText(bytes(self.preview.readAllStandardError()).decode(errors="replace")[-180:])

    def reject(self):
        if self.worker.state() != QProcess.NotRunning:
            self.status.setText("Cancel the running benchmark before closing.")
            return
        if self.dirty:
            answer = QMessageBox.question(self, "Unsaved reference", "Save reference changes before closing?",
                                          QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                                          QMessageBox.Cancel)
            if answer == QMessageBox.Cancel or (answer == QMessageBox.Save and not self.save()):
                return
        self.end_timer()
        self.stop_audio()
        self.temp.cleanup()
        super().reject()
