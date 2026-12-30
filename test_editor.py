import os
import subprocess
from array import array

import pytest

from editor import Edit, Project, render_args


def ffmpeg(*args):
    return subprocess.check_output(["ffmpeg", "-v", "error", *args])


@pytest.fixture(autouse=True)
def local_preferences(tmp_path, monkeypatch):
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")


@pytest.fixture
def movie(tmp_path, request):
    extension = getattr(request, "param", "mp4")
    source = tmp_path / f"sample movie.{extension}"
    ffmpeg("-f", "lavfi", "-i", "color=white:s=320x180:d=6",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
           "-c:v", "libx264", "-c:a", "aac", source)
    return Project.open(source)


def test_project(movie):
    movie.save([Edit(500, 1200, "Mute")])
    with pytest.raises(ValueError):
        movie.save([Edit(1000, 1000, "Mute")])
    assert Project.open(movie.source) == movie


@pytest.mark.parametrize("span", [None, (2000, 5000)])
def test_filters(movie, span):
    movie.save([Edit(3000, 4000, "Mute"), Edit(3500, 4500, "Blackout")])
    dest = movie.source.with_name("output.mp4")
    ffmpeg(*render_args(movie, dest, span))
    for time, muted, black in [(2.5, False, False), (3.25, True, False),
                               (3.75, True, True), (4.25, False, True), (4.75, False, False)]:
        seek = ("-ss", str(time - (2 if span else 0)), "-i", dest)
        audio = ffmpeg(*seek, "-t", "0.1", "-f", "s16le", "-")
        frame = ffmpeg(*seek, "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        assert len(frame) == 320 * 180
        assert (max(frame) < 10) == black
        assert (max(array("h", audio)) < 100) == muted


def confirm_next_edit():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    QTimer.singleShot(0, lambda: QApplication.activeModalWidget().accept())


@pytest.mark.parametrize("movie", ["mp4", "mkv"], indirect=True)
def test_window(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window, QMessageBox
    from unittest.mock import Mock
    from PySide6.QtCore import QUrl
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[-1]))
    window = Window()
    window.show()
    drag = Mock()
    drag.mimeData.return_value.urls.return_value = [QUrl.fromLocalFile(str(movie.source))]
    window.dragEnterEvent(drag)
    drag.acceptProposedAction.assert_called_once()

    def select_movie(parent, title, directory, patterns):
        assert f"*{movie.source.suffix}" in patterns
        return str(movie.source), patterns

    monkeypatch.setattr("main.QFileDialog.getOpenFileName", select_movie)
    window.choose()
    window.select(3000, 4000)
    confirm_next_edit()
    window.save.click()
    assert Project.open(movie.source).edits == [Edit(3000, 4000, "Mute")]
    window.seek(3500)
    assert window.audio.isMuted()
    window.review.click()
    for _ in range(200):
        QTest.qWait(25)
        if not window.work:
            break
    assert not errors
    assert window.preview
    assert not window.audio.isMuted()
    window.original()
    for _ in range(100):
        QTest.qWait(20)
        if window.pending_seek is None:
            break
    assert window.player.position() == 3500
    assert window.audio.isMuted()
    target = movie.source.with_name("copy.mp4")
    window.render(target, None)
    for _ in range(200):
        QTest.qWait(25)
        if not window.work:
            break
    assert not errors
    assert Project.open(target).duration == movie.duration
    window.items.setCurrentRow(0)
    window.remove.click()
    assert not window.audio.isMuted()
    assert not Project.open(movie.source).edits
    window.close()
    app.processEvents()


def test_silent_video(movie):
    path = movie.source.with_name("silent.mp4")
    ffmpeg("-i", movie.source, "-an", "-c:v", "copy", path)
    silent = Project.open(path)
    with pytest.raises(ValueError):
        silent.save([Edit(200, 500, "Mute")])
    silent.save([Edit(200, 500, "Blackout"), Edit(800, 5300, "Skip")])
    dest = path.with_name("hidden.mp4")
    ffmpeg(*render_args(silent, dest))
    assert not Project.open(dest).audio
    assert abs(Project.open(dest).duration - 1500) < 60


def test_live_playback(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    movie.save([Edit(400, 1200, "Mute"), Edit(800, 1600, "Blackout")])
    window = Window()
    try:
        window.load(movie.source)
        window.seek(800)
        assert window.audio.isMuted() and window.screen.currentWidget() == window.black
        window.filtered.click()
        assert not window.audio.isMuted() and window.screen.currentWidget() == window.video
        window.filtered.click()
        assert window.audio.isMuted()
        window.seek(1200)
        assert not window.audio.isMuted() and window.screen.currentWidget() == window.black
        window.seek(0)
        window.toggle()
        states = []
        for _ in range(160):
            QTest.qWait(25)
            states.append((window.audio.isMuted(), window.screen.currentWidget() == window.black))
            if window.player.position() > 1800:
                break
        assert set(states) == {(False, False), (True, False), (True, True), (False, True)}
        assert states[-1] == (False, False)
    finally:
        window.close()
        app.processEvents()



def test_phrase_matching():
    import speech
    words = [["Class", 0, 50], ["Oh,", 60, 90], ["HELL!", 110, 250],
             ["oh", 300, 400], ["hell", 2000, 2500]]
    settings = dict(words=["ass", "oh", "oh hell", "hell"], padding=100)
    matches = speech.match(words, settings, 2500, [], set())
    assert [(m.start, m.end, m.phrase) for m in matches] == [
        (0, 350, "oh hell"), (200, 500, "oh"), (1900, 2500, "hell")]
    assert speech.match(words, settings, 2500, [Edit(0, 500, "Mute")],
                        {matches[-1].key}) == []


def accept_no_reason(dialog):
    dialog.accept()
    return dialog.result()


def test_review_and_rescan(movie, monkeypatch):
    import speech
    import filters
    from editor import atomic_json
    from main import QApplication, Window
    from PySide6.QtTest import QTest
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(filters, "SETTINGS", movie.source.with_suffix(".settings.json"))
    words = [["hello", 500, 800], ["test", 1200, 1800], ["second", 3100, 3500]]
    cache = movie.source.with_suffix(".transcript.json")
    atomic_json(cache, dict(source=speech.fingerprint(movie.source), words=words))
    manual = Edit(100, 500, "Blackout")
    movie.save([manual])
    window = Window()
    try:
        window.load(movie.source)
        dialog = filters.Filters(window)
        dialog.words.setPlainText("TEST\nsecond")
        dialog.accept()
        window.start_scan(dialog.settings)
        assert window.reviewing and window.items.count() == 2
        assert window.project.edits == [manual]
        assert "test" in window.hint.text()
        window.select(950, 1820)
        window.approve.click()
        saved = Project.open(movie.source)
        assert saved.edits == [manual, Edit(950, 1820, "Mute")]
        assert saved.edits[1].phrase == "test"
        assert len(saved.pending) == 1
        window.load(movie.source)
        window.tabs.setCurrentIndex(1)
        monkeypatch.setattr("main.EventDialog.exec", accept_no_reason)
        window.reject.click()
        assert not Project.open(movie.source).pending
        window.start_scan(dict(words=["second", "hello"], padding=50))
        assert [s.phrase for s in window.project.pending] == ["hello"]
        window.start_scan(dialog.settings, reset=True)
        assert [s.phrase for s in window.project.pending] == ["second"]
        assert window.project.edits == saved.edits
        assert speech.cached_words(movie.source) == words
        cache.write_text("{")
        assert speech.cached_words(movie.source) is None
        window.start_scan(dialog.settings)
        assert window.scanning
        window.cancel.click()
        for _ in range(100):
            QTest.qWait(25)
            if not window.work:
                break
        assert not window.scanning and window.status.text() == "Cancelled"
        assert Project.open(movie.source) == window.project
    finally:
        window.close()
        app.processEvents()


@pytest.mark.parametrize("span", [None, (500, 5500)])
def test_skip_timing(movie, span):
    from editor import skips
    movie.save([Edit(1000, 2000, "Skip"), Edit(1500, 2500, "Skip"),
                Edit(3000, 3500, "Skip"), Edit(4000, 4900, "Mute"),
                Edit(4100, 4800, "Blackout")])
    assert skips(movie.edits, 0, 6000) == [(1000, 2500), (3000, 3500)]
    target = movie.source.with_name("cut.mp4")
    ffmpeg(*render_args(movie, target, span))
    assert abs(Project.open(target).duration - (3000 if span else 4000)) < 60
    for position, filtered in [(1.7, False), (2.3, True), (2.95, False)]:
        seek = ("-ss", str(position - (0.5 if span else 0)), "-i", target)
        samples = ffmpeg(*seek, "-t", "0.1", "-f", "s16le", "-")
        frame = ffmpeg(*seek, "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        assert (max(array("h", samples)) < 100) == filtered
        assert (max(frame) < 10) == filtered
    with pytest.raises(ValueError):
        movie.save([Edit(0, 6000, "Skip")])


def test_speech_fallback(monkeypatch):
    import ctranslate2
    import speech
    attempts = []

    def transcribe(path, duration, device, name):
        attempts.append(device)
        if device == "cuda":
            raise RuntimeError("CUDA libraries unavailable")

    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)
    monkeypatch.setattr(speech, "transcribe", transcribe)
    speech.run("sample", 2000, True)
    assert attempts == ["cuda", "cpu"]


def test_phase_three(movie, monkeypatch):
    import json
    import filters
    import speech
    from editor import atomic_json
    from main import QApplication, Window, QMessageBox, Qt
    from PySide6.QtTest import QTest
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    settings = movie.source.with_suffix(".settings.json")
    monkeypatch.setattr(filters, "SETTINGS", settings)
    atomic_json(settings, dict(words=["example"], padding=175))
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[-1]))
    srt = movie.source.with_suffix(".srt")
    srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nAn <i>example</i>.\n\n"
                   "2\n00:00:04,000 --> 00:00:05,000\nAnother example!\n", encoding="utf8")
    embedded = movie.source.with_name("subbed.mp4")
    ffmpeg("-i", movie.source, "-i", srt, "-c", "copy", "-c:s", "mov_text", embedded)
    window = Window()
    window.show()

    def wait_until(done):
        for _ in range(200):
            QTest.qWait(25)
            if done():
                break
        assert not errors
        assert done()

    try:
        window.load(movie.source)
        dialog = filters.Filters(window)
        assert dialog.padding.value() == 175
        monkeypatch.setattr(filters.QInputDialog, "getText", lambda *a: ("Kids", True))
        dialog.duplicate()
        dialog.padding.setValue(100)
        dialog.sources.setCurrentIndex(1)
        dialog.only.setChecked(True)
        dialog.accept()
        saved = json.loads(settings.read_text())
        assert saved["profiles"]["Family"]["padding"] == 175
        assert saved["profiles"]["Kids"]["padding"] == 100
        window.start_scan(dialog.settings)
        wait_until(lambda: not window.work and bool(window.wave.samples))
        assert window.reviewing and len(window.project.pending) == 2
        assert window.track.selection == (900, 2100)
        from PySide6.QtCore import QPoint
        handle = QPoint(window.wave.x(900), 10)
        QTest.mousePress(window.wave, Qt.LeftButton, pos=handle)
        QTest.mouseMove(window.wave, QPoint(window.wave.x(750), 10))
        QTest.mouseRelease(window.wave, Qt.LeftButton, pos=handle)
        assert abs(window.track.selection[0] - 750) < 12
        corrected = window.track.selection
        window.approve.click()
        assert window.project.edits == [Edit(*corrected, "Mute")]
        note = window.project.notes[-1]
        assert note["kind"] == "Timing correction"
        assert (note["start"], note["end"]) == corrected
        window.undo.click()
        assert not window.project.notes
        window.select(900, 2100)
        window.approve.click()
        assert window.project.edits == [Edit(900, 2100, "Mute")]
        assert window.project.notes[-1]["kind"] == "Confirmed"
        window.undo.click()
        assert not window.project.edits and len(window.project.pending) == 2
        window.redo.click()
        assert Project.open(movie.source).edits == [Edit(900, 2100, "Mute")]
        window.load(embedded)
        assert not window.undo.isEnabled()
        atomic_json(embedded.with_suffix(".transcript.json"),
                    dict(source=speech.fingerprint(embedded), words=[["example", 1200, 1500]]))
        window.start_scan(dict(words=["example"], padding=0, subtitles=window.project.subtitles[0][0]))
        wait_until(lambda: not window.work)
        assert [(m.start, m.end) for m in window.project.pending] == [(1200, 1500), (4000, 5000)]
        window.tabs.setCurrentIndex(0)
        window.select(400, 2000)
        QTest.keyClick(window, Qt.Key_S)
        confirm_next_edit()
        QTest.keyClick(window, Qt.Key_Return)
        assert window.project.edits == [Edit(400, 2000, "Skip")]
        window.seek(0)
        window.toggle()
        seen = []
        window.player.positionChanged.connect(seen.append)
        wait_until(lambda: window.player.position() >= 2000)
        assert not any(650 < pos < 1900 for pos in seen)
        window.player.pause()
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        assert not window.project.edits
    finally:
        window.close()
        app.processEvents()


def test_offline_help(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import filters
    from main import QApplication, Window, Qt
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(filters, "SETTINGS", movie.source.with_suffix(".settings.json"))
    window = Window()
    window.show()
    app.processEvents()
    try:
        QTest.keyClick(window, Qt.Key_F1)
        app.processEvents()
        guide = window.help_dialog
        assert guide.isVisible() and not guide.isModal()
        assert "Quick start" in guide.page.toPlainText()
        QTest.keyClicks(guide.search, "waveform")
        assert guide.topics.currentItem().text() == "Trim with the waveform"
        assert guide.page.extraSelections()
        assert window.filtered.isChecked()
        guide.search.setText("no matching topic here")
        assert "No matching topics" in guide.page.toPlainText()
        window.open_help("Keyboard shortcuts")
        assert "Ctrl+Z" in guide.page.toPlainText()
        QTest.keyClick(guide.search, Qt.Key_Escape)
        assert not guide.isVisible()
        window.load(movie.source)
        dialog = filters.Filters(window)
        dialog.show()
        app.processEvents()
        QTest.keyClick(dialog, Qt.Key_F1)
        assert dialog.help_dialog.topics.currentItem().text() == "Scan language"
        dialog.sources.addItem("example.srt")
        dialog.sources.setCurrentIndex(1)
        dialog.open_help()
        assert dialog.help_dialog.topics.currentItem().text() == "Use subtitles"
        dialog.close()
    finally:
        window.close()
        app.processEvents()


def test_visual_boundaries_and_cache(movie):
    import visual

    class Detector:
        def detect(self, pixels):
            assert pixels.shape == (180, 320, 3)
            return [{"class": "FACE_FEMALE", "score": 0.95},
                    {"class": "BUTTOCKS_EXPOSED", "score": 0.81}]

    visual.scan(movie.source, movie.duration, 2, Detector())
    hits = visual.cached_hits(movie.source, 2)
    assert len(hits) == 12 and visual.cached_hits(movie.source, 4) is None
    selected = [hits[0], hits[2], hits[10], hits[11]]
    items = visual.suggestions(selected, visual.DEFAULTS, movie, set())
    assert [(s.start, s.end) for s in items] == [(0, 1750), (4250, 6000)]
    assert not visual.suggestions(selected, dict(visual.DEFAULTS, threshold=90), movie, set())
    movie.save([Edit(4000, 6000, "Blackout")])
    assert not visual.suggestions(selected, visual.DEFAULTS, movie, {items[0].key})


@pytest.mark.parametrize("action", ["Blur", "Pixelate"])
def test_visual_effects(movie, action):
    path = movie.source.with_name("pattern.mp4")
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:d=3", "-c:v", "libx264", path)
    project = Project.open(path)
    project.save([Edit(1000, 2000, action)])
    assert Project.open(path) == project
    output = path.with_name("masked.mp4")
    ffmpeg(*render_args(project, output))
    for t in ["0.5", "1.5", "2.5"]:
        def pixels(file):
            return ffmpeg("-ss", t, "-i", file, "-frames:v", "1", "-pix_fmt", "gray",
                          "-f", "rawvideo", "-")
        before, after = pixels(path), pixels(output)
        assert len(before) == len(after) == 320 * 180
        difference = sum(abs(a-b) for a, b in zip(before, after)) / len(before)
        assert (difference > 8) == (t == "1.5")
        assert max(after) > 80


def test_visual_workflow(movie, monkeypatch):
    import speech
    import visual
    from editor import atomic_json
    from main import QApplication, Window, QMessageBox
    from PySide6.QtTest import QTest
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[-1]))
    window = Window()
    window.show()

    def wait():
        for _ in range(400):
            QTest.qWait(25)
            if not window.work:
                break
        assert not errors and not window.work

    try:
        source = movie.source
        window.load(source)
        atomic_json(source.with_suffix(".transcript.json"),
                    dict(source=speech.fingerprint(source), words=[["test", 100, 300]]))
        words = dict(words=["test"], padding=0)
        window.start_scan(words)
        window.start_visual(visual.DEFAULTS)
        wait()
        assert visual.cached_hits(source, 2) == []
        assert len(window.project.pending) == 1
        atomic_json(source.with_suffix(".visual.json"),
                    dict(source=visual.identity(source, 2),
                         hits=[[3000, "BUTTOCKS_EXPOSED", 0.8]]))
        window.start_visual(visual.DEFAULTS)
        assert window.items.currentRow() == 1 and window.shielded
        assert window.screen.currentWidget() == window.shield
        assert not window.project.edits
        window.replay.click()
        assert not window.shielded
        window.replay.click()
        assert window.shielded
        window.visual_action.setCurrentText("Blur")
        window.proposed.click()
        wait()
        assert window.preview and not window.project.edits
        window.original()
        assert window.screen.currentWidget() == window.shield
        window.approve.click()
        assert Project.open(source).edits == [Edit(2250, 3750, "Blur")]
        window.seek(2500)
        QTest.qWait(150)
        assert window.live_effect == "Blur"
        assert window.screen.currentWidget() == window.effect_view
        window.undo.click()
        window.start_scan(words, True)
        assert len(window.project.pending) == 2
        window.items.setCurrentRow(1)
        monkeypatch.setattr("main.EventDialog.exec", accept_no_reason)
        window.reject.click()
        window.start_visual(visual.DEFAULTS)
        assert len(window.project.pending) == 1
        window.start_visual(dict(visual.DEFAULTS, reset=True, action="Skip"))
        window.approve.click()
        assert Project.open(source).edits == [Edit(2250, 3750, "Skip")]
        assert not window.project.pending[0].visual
        window.start_visual(dict(visual.DEFAULTS, fps=4))
        assert window.visual_scan
        window.cancel.click()
        wait()
        assert window.status.text() == "Cancelled"
        assert Project.open(source) == window.project
    finally:
        window.close()
        app.processEvents()


def test_review_shortcuts(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from editor import Suggestion
    from main import QApplication, Window, EventDialog
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    window.activateWindow()

    def key(code, modifiers=Qt.NoModifier):
        QTest.keyClick(window.focusWidget() or window, code, modifiers)
        app.processEvents()

    def wait_for(condition):
        for _ in range(300):
            QTest.qWait(25)
            if condition():
                return
        pytest.fail(window.status.text())

    try:
        window.load(movie.source)
        wait_for(lambda: window.player.duration())
        window.replace_queue([Suggestion("500-800:first", 500, 800, "first", "one"),
                              Suggestion("3100-3500:second", 3100, 3500, "second", "two")], set(), False)
        wait_for(lambda: window.items.hasFocus() and window.player.duration())
        assert window.review_bar.isVisible() and not window.save.isVisible()
        key(Qt.Key_Down)
        assert window.items.currentRow() == 1
        key(Qt.Key_Up)
        assert window.items.currentRow() == 0
        key(Qt.Key_Q)
        assert window.player.isPlaying()
        key(Qt.Key_W)
        wait_for(lambda: window.preview and window.player.duration())
        window.player.setPosition(window.player.duration() - 100)
        wait_for(lambda: not window.preview and window.pending_seek is None)
        assert window.items.hasFocus() and window.items.currentRow() == 0
        key(Qt.Key_A)
        assert window.project.edits == [Edit(500, 800, "Mute")]
        assert window.project.pending[0].phrase == "second"
        from PySide6.QtCore import QTimer
        dialogs = []

        def answer(code):
            dialog = app.activeModalWidget()
            if isinstance(dialog, EventDialog):
                dialogs.append(dialog.kind.currentText())
                QTest.keyClick(dialog, code)
                if dialog.isVisible():
                    dialog.reject()

        for code, modifier in [(Qt.Key_D, Qt.ShiftModifier), (Qt.Key_Delete, Qt.NoModifier)]:
            QTimer.singleShot(0, lambda: answer(Qt.Key_Escape))
            key(code, modifier)
            window.activateWindow()
            app.processEvents()
            assert len(window.project.pending) == 1
        QTimer.singleShot(0, lambda: answer(Qt.Key_Return))
        key(Qt.Key_D)
        window.activateWindow()
        app.processEvents()
        assert dialogs == ["No reason"] * 3
        assert not window.reviewing and not window.project.pending
        assert [note["kind"] for note in Project.open(movie.source).notes] == ["Confirmed"]
        key(Qt.Key_A)
        key(Qt.Key_D)
        assert window.project.edits == [Edit(500, 800, "Mute")]
        key(Qt.Key_Z, Qt.ControlModifier)
        assert window.reviewing and window.project.pending[0].phrase == "second"
    finally:
        window.close()
        app.processEvents()


def test_review_timing_on_blur(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt, QTime
    from PySide6.QtTest import QTest
    from editor import Suggestion
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    window.activateWindow()
    try:
        window.load(movie.source)
        first = Suggestion("500-800:first", 400, 900, "first", "one")
        second = Suggestion("3100-3500:second", 3100, 3500, "second", "two")
        window.replace_queue([first, second], set(), False)
        QTest.qWait(150)
        window.start.setFocus()
        window.start.setTime(QTime.fromMSecsSinceStartOfDay(450))
        assert window.project.pending[0] == first
        position = window.items.visualItemRect(window.items.item(1)).center()
        QTest.mouseClick(window.items.viewport(), Qt.LeftButton, pos=position)
        saved = Project.open(movie.source)
        assert saved.pending[0].start == 450 and saved.pending[1] == second
        assert not saved.edits and window.items.currentRow() == 1
        assert "00:00:00.450" in window.items.item(0).text()
        window.undo.click()
        assert window.project.pending == [first, second]
        window.redo.click()
        window.items.setCurrentRow(0)
        assert window.proposal_note("Confirmed")["start"] == 450
        window.start.setFocus()
        window.start.setTime(QTime.fromMSecsSinceStartOfDay(1200))
        window.end.setFocus()
        assert window.project.pending[0].start == 450
        window.end.setTime(QTime.fromMSecsSinceStartOfDay(1500))
        window.items.setFocus()
        assert window.project.pending[0].start == 1200
        assert window.project.pending[0].end == 1500
        window.approve.click()
        saved = Project.open(movie.source)
        assert saved.edits == [Edit(1200, 1500, "Mute")]
        assert saved.pending == [second]
        assert len(saved.notes) == 1
        note = saved.notes[0]
        assert (note["kind"], note["start"], note["end"]) == ("Timing correction", 1200, 1500)
        window.undo.click()
        window.load(movie.source)
        window.tabs.setCurrentIndex(1)
        assert window.proposal_note("Confirmed")["kind"] == "Timing correction"
        window.select(first.start, first.end)
        window.approve.click()
        note = window.project.notes[-1]
        assert (note["kind"], note["start"], note["end"]) == ("Confirmed", 500, 800)
    finally:
        window.close()
        app.processEvents()


def test_live_mute_loop(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt, QTime
    from PySide6.QtTest import QTest
    from editor import Suggestion
    from main import QApplication, Window, EventDialog
    import mute_loop
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    window.activateWindow()
    loop = window.loop

    def key(code):
        QTest.keyClick(window.focusWidget() or window, code)
        app.processEvents()

    def wait_for(condition):
        for _ in range(250):
            QTest.qWait(10)
            if condition():
                return
        pytest.fail(f"{window.mode.text()} at {window.player.position()} ms")

    try:
        window.load(movie.source)
        wait_for(lambda: window.player.duration())
        assert loop.isVisible() and not loop.active
        window.replace_queue([Suggestion("500-1200:first", 500, 1200, "first", "one"),
                              Suggestion("4800-5500:last", 4800, 5500, "last", "two"),
                              Suggestion("visual", 5500, 5800, "scene", "three", "Blackout")], set(), False)
        assert loop.isVisible() and loop.gap.value() == 0.5
        key(Qt.Key_L)
        assert loop.active and not window.work
        wait_for(window.audio.isMuted)
        key(Qt.Key_Q)
        assert not loop.proposed
        window.player.setPosition(800)
        assert not window.audio.isMuted()
        key(Qt.Key_W)
        assert loop.proposed and not window.work
        key(Qt.Key_Space)
        assert not window.player.isPlaying()
        key(Qt.Key_Space)
        assert window.player.isPlaying()
        window.player.setPosition(3150)
        wait_for(loop.wait.isActive)
        assert loop.wait.interval() == 500 and not window.player.isPlaying()
        wait_for(window.player.isPlaying)
        assert window.player.position() < 500

        window.player.setPosition(3150)
        wait_for(loop.wait.isActive)
        wave = window.wave
        QTest.mousePress(wave, Qt.LeftButton, pos=QPoint(wave.x(500), 5))
        QTest.mouseMove(wave, QPoint(wave.x(350), 5))
        QTest.qWait(550)
        assert not window.player.isPlaying() and not loop.wait.isActive()
        QTest.mouseRelease(wave, Qt.LeftButton, pos=QPoint(wave.x(350), 5))
        assert window.player.isPlaying() and abs(window.track.selection[0] - 350) < 15
        assert not window.project.edits
        window.end.setFocus()
        window.end.setTime(QTime.fromMSecsSinceStartOfDay(1500))
        assert not window.player.isPlaying()
        window.items.setFocus()
        assert window.player.isPlaying() and loop.ending == 3500
        loop.gap.setValue(0.2)
        assert loop.context.value() == 2.0
        loop.context.setValue(0.2)
        assert loop.starting == window.track.selection[0] - 200
        assert loop.ending == 1700
        another = mute_loop.MuteLoop(window)
        assert another.gap.value() == 0.2
        assert another.context.value() == 0.2
        loop.context.setValue(2.0)
        another.deleteLater()
        key(Qt.Key_R)
        assert not loop.active
        wait_for(lambda: window.preview and window.player.duration())
        window.player.pause()
        # The fixture has a continuous tone. Both samples are inside the
        # expanded timing but outside the scanned suggestion.
        for offset in ("0.42", "1.35"):
            pcm = ffmpeg("-ss", offset, "-i", window.clip, "-t", "0.05", "-f", "s16le", "-")
            assert max(map(abs, array("h", pcm))) < 10
        key(Qt.Key_Escape)
        wait_for(lambda: not window.preview and window.pending_seek is None)
        loop.button.click()
        key(Qt.Key_Escape)
        assert not loop.active and not window.player.isPlaying()
        loop.button.click()
        window.approve.click()
        assert not loop.active and not window.player.isPlaying()
        loop.button.click()
        window.player.setPosition(5950)
        wait_for(loop.wait.isActive)
        wait_for(window.player.isPlaying)
        assert 2750 <= window.player.position() < 3500
        monkeypatch.setattr(EventDialog, "exec", accept_no_reason)
        window.reject.click()
        assert not loop.active and not loop.isVisible() and window.shielded
        key(Qt.Key_L)
        assert not loop.active
    finally:
        window.close()
        app.processEvents()


def test_edit_word_survives_update_and_reopen(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from editor import Suggestion
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    window = Window()
    try:
        window.load(movie.source)
        window.replace_queue([Suggestion("500-700:hello", 400, 800, "hello", "context")], set(), False)
        window.approve.click()
        assert "hello" in window.items.item(0).text()
        window.items.setCurrentRow(0)
        window.select(350, 850)
        confirm_next_edit()
        window.save.click()
        window.load(movie.source)
        text = window.items.item(0).text()
        assert all(value in text for value in ("Mute", "hello", "00:00:00.350", "00:00:00.850"))
    finally:
        window.close()
        app.processEvents()


def test_legacy_edit_words(movie):
    import json
    from benchmark import event
    from editor import atomic_json
    movie.save([Edit(400, 800, "Mute"), Edit(900, 1300, "Mute"), Edit(1500, 2000, "Mute")],
               notes=[event(500, 700, "hello"), event(900, 1300, "second", "Timing correction"),
                      event(1550, 1600, "one"), event(1700, 1800, "two"),
                      event(500, 700, "ignored", "False alarm")])
    data = json.loads(movie.file.read_text(encoding="utf8"))
    for edit in data["edits"]:
        del edit["phrase"]
    atomic_json(movie.file, data)
    restored = Project.open(movie.source)
    assert [edit.phrase for edit in restored.edits] == ["hello", "second", ""]


def test_mask_words(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from editor import Suggestion
    from main import QApplication, Window
    from PySide6.QtCore import QTime
    app = QApplication.instance() or QApplication([])
    window = Window()
    try:
        window.load(movie.source)
        phrases = ["ass", "bitch", "son of a bitch"]
        expected = ["a**", "b****", "s** ** * *****"]
        suggestions = [Suggestion(str(i), 1000*i, 1000*i+500, phrase, f"other bitch [{phrase}]")
                       for i, phrase in enumerate(phrases)]
        window.replace_queue(suggestions, set(), False)
        window.items.setCurrentRow(2)
        window.select(2100, 2600)
        window.mask_words.click()
        assert window.items.currentRow() == 2 and window.track.selection == (2100, 2600)
        for i, masked in enumerate(expected):
            assert window.items.item(i).text().endswith(masked)
            assert window.items.item(i).toolTip() == masked
        assert window.hint.text().endswith(expected[2])
        assert "bitch" not in window.hint.text()
        window.start.setTime(QTime.fromMSecsSinceStartOfDay(2150))
        window.finish_timing()
        assert window.items.item(2).text().endswith(expected[2])
        window.approve.click()
        window.tabs.setCurrentIndex(0)
        assert expected[2] in window.items.item(0).text()
        assert "bitch" not in window.items.item(0).toolTip()
        saved = Project.open(movie.source)
        assert saved.edits[0].phrase == saved.notes[0]["phrase"] == phrases[2]
        window.preferences.sync()
        window.close()
        window = Window()
        window.load(movie.source)
        assert window.mask_words.isChecked()
        assert expected[2] in window.items.item(0).text()
        window.mask_words.click()
        assert phrases[2] in window.items.item(0).text()
        window.tabs.setCurrentIndex(1)
        assert window.items.item(0).text().endswith(phrases[0])
        assert suggestions[0].context in window.hint.text()
    finally:
        window.close()
        app.processEvents()


def test_new_edit_at_playhead(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    saved = [Edit(200, 500, "Mute")]
    movie.save(saved)
    window = Window()
    window.show()
    window.activateWindow()
    try:
        window.load(movie.source)
        for _ in range(100):
            QTest.qWait(20)
            if window.player.duration():
                break
        window.zoom.setCurrentIndex(0)
        window.items.setCurrentRow(0)
        window.seek(2600)
        window.player.play()
        QTest.qWait(100)
        assert window.player.isPlaying()
        window.add.click()
        pos = window.player.position()
        assert not window.player.isPlaying()
        assert window.items.currentRow() == -1 and window.save.text() == "Add edit"
        assert window.wave.start == pos - 2000
        assert window.wave.selection == window.track.selection == (pos, pos + 1000)
        assert "gold handles" in window.status.text()
        assert "New edit" in window.hint.text()
        window.seek(5800)
        QTest.keyClick(window, Qt.Key_N, Qt.ControlModifier)
        assert window.track.selection == (5800, movie.duration)
        assert Project.open(movie.source).edits == saved
        assert not window.undo_stack
        confirm_next_edit()
        window.save.click()
        assert Project.open(movie.source).edits == [*saved, Edit(5800, movie.duration, "Mute")]
    finally:
        window.close()
        app.processEvents()


def test_timeline_scrub(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from main import QApplication, Window, QToolTip, stamp
    app = QApplication.instance() or QApplication([])
    saved = [Edit(500, 1200, "Mute"), Edit(2000, 3000, "Blackout"), Edit(3100, 3600, "Blur")]
    movie.save(saved)
    window = Window()
    window.show()
    track = window.track

    def point(percent):
        return QPoint(6 + round((track.width() - 12) * percent / 100), 27)

    def time_at(percent):
        return round((point(percent).x() - 6) * movie.duration / (track.width() - 12))

    try:
        window.load(movie.source)
        for _ in range(100):
            QTest.qWait(20)
            if window.player.duration():
                break
        window.zoom.setCurrentIndex(0)
        window.items.setCurrentRow(0)
        window.select(700, 1100)
        centers = []
        original_center = window.wave.center
        def center(ms):
            centers.append(ms)
            original_center(ms)
        monkeypatch.setattr(window.wave, "center", center)
        seeks = []
        track.seek.connect(seeks.append)
        tooltips = []
        monkeypatch.setattr(QToolTip, "showText", lambda pos, text, owner: tooltips.append(text))
        # Send hover directly so offscreen windows from other tests cannot intercept it.
        pos = point(40)
        app.sendEvent(track, QMouseEvent(QEvent.MouseMove, pos, track.mapToGlobal(pos),
                                         Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        assert tooltips[-1] == stamp(time_at(40))
        QTest.mousePress(track, Qt.LeftButton, pos=point(40))
        assert window.screen.currentWidget() == window.black
        assert window.audio.isMuted()
        for percent in range(45, 56):
            QTest.mouseMove(track, point(percent))
        QTest.qWait(110)
        assert len(seeks) < 6 and seeks[-1] == time_at(55)
        assert window.live_effect == "Blur"
        sink = window.video.videoSink()
        for _ in range(50):
            if abs(sink.videoFrame().startTime() // 1000 - time_at(55)) < 50:
                break
            QTest.qWait(10)
        assert abs(sink.videoFrame().startTime() // 1000 - time_at(55)) < 50
        assert not centers
        QTest.mouseMove(track, point(80))
        QTest.mouseRelease(track, Qt.LeftButton, pos=point(85))
        for _ in range(50):
            QTest.qWait(10)
            if window.screen.currentWidget() == window.video:
                break
        assert abs(sink.videoFrame().startTime() // 1000 - time_at(85)) < 50
        assert window.player.position() == time_at(85)
        assert not window.player.isPlaying() and not window.audio.isMuted()
        assert window.screen.currentWidget() == window.video
        assert centers == [time_at(85)]
        assert window.items.currentRow() == 0
        assert window.wave.selection == track.selection == (700, 1100)
        QTest.mouseClick(track, Qt.LeftButton, pos=point(15))
        assert window.audio.isMuted() and not window.player.isPlaying()
        window.filtered.click()
        window.player.play()
        QTest.qWait(60)
        QTest.mousePress(track, Qt.LeftButton, pos=point(40))
        assert not window.player.isPlaying() and window.audio.isMuted()
        assert window.screen.currentWidget() == window.video
        QTest.mouseRelease(track, Qt.LeftButton, pos=point(45))
        assert window.player.isPlaying() and not window.audio.isMuted()
        assert window.wave.selection == (700, 1100)
        assert window.project.edits == saved and not window.undo_stack
    finally:
        window.close()
        app.processEvents()


def test_fast_forward(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtTest import QTest
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    movie.save([Edit(1200, 2400, "Mute"), Edit(3000, 4500, "Blackout")])
    window = Window()
    window.show()
    window.activateWindow()
    player = window.player

    def key(code):
        QTest.keyClick(window.focusWidget() or window, code)
        app.processEvents()

    try:
        window.load(movie.source)
        for _ in range(100):
            QTest.qWait(20)
            if player.duration():
                break
        for rate in (2, 3, 5, 7, 10, 15, 20, 1):
            window.fast_forward.click()
            assert player.isPlaying() and player.playbackRate() == rate
            assert window.audio.isMuted() == (rate > 1)
            assert window.fast_forward.isChecked() == (rate > 1)
        window.items.setFocus()
        window.seek(0)
        key(Qt.Key_Right)
        key(Qt.Key_Right)
        assert player.playbackRate() == 3
        for rate in (5, 7, 10, 15, 20, 20):
            key(Qt.Key_Right)
            assert player.playbackRate() == rate
        for rate in (15, 10, 7, 5, 3, 2):
            key(Qt.Key_Left)
            assert player.playbackRate() == rate
        window.play.click()
        assert player.isPlaying() and player.playbackRate() == 1
        assert not window.audio.isMuted(), (player.position(), window.track.position, window.speed, window.mode.text())
        window.fast_forward.click()
        key(Qt.Key_Space)
        assert not player.isPlaying() and player.playbackRate() == 1
        window.start.setFocus()
        key(Qt.Key_Right)
        assert player.playbackRate() == 1 and not player.isPlaying()
        window.seek(1500)
        window.fast_forward.click()
        window.play.click()
        assert window.audio.isMuted()
        window.seek(3200)
        window.fast_forward.click()
        assert window.screen.currentWidget() == window.black
        window.filtered.click()
        assert window.screen.currentWidget() == window.video
        assert window.audio.isMuted()
        QTest.mouseClick(window.track, Qt.LeftButton, pos=QPoint(40, 20))
        assert player.isPlaying() and player.playbackRate() == 1
        assert not window.audio.isMuted(), (player.position(), window.track.position, window.speed, window.mode.text())
        window.fast_forward.click()
        window.load(movie.source)
        assert player.playbackRate() == 1 and not window.audio.isMuted()
        window.seek(5700)
        window.fast_forward.click()
        for _ in range(100):
            QTest.qWait(20)
            if not player.isPlaying() and player.playbackRate() == 1:
                break
        assert player.playbackRate() == 1 and not window.audio.isMuted()
    finally:
        window.close()
        app.processEvents()


def test_flag_existing_edit_and_update_miss(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit
    from main import QApplication, Window, QMessageBox
    from editor import Suggestion
    import feedback
    app = QApplication.instance() or QApplication([])
    movie.save([Edit(500, 800, "Mute")])
    monkeypatch.setattr(feedback.speech, "cached_words",
                        lambda *args: [("before", 0, 250), ("test", 500, 800), ("far", 4800, 5000)])
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[-1]))
    window = Window()
    window.show()
    window.activateWindow()
    def submit(form):
        assert form.windowTitle() == "Update edit"
        assert not form.check.isChecked() and not form.phrase.isEnabled()
        form.check.click()
        assert form.phrase.isEnabled() and form.category.currentText() == "Language"
        form.accept()
        assert not form.result() and warnings and not window.project.notes and not window.undo_stack
        assert form.phrase.echoMode() == QLineEdit.Password
        QTest.keyClicks(form.phrase, "some missed words")
        assert window.track.selection == (500, 800) and window.action.currentText() == "Mute"
        form.accept()
        return form.result()

    monkeypatch.setattr(feedback.EditDialog, "exec", submit)
    try:
        window.load(movie.source)
        QTest.qWait(100)
        window.items.setCurrentRow(0)
        window.mask_words.click()
        window.save.click()
        saved = Project.open(movie.source)
        assert len(saved.edits) == len(saved.notes) == 1
        note = saved.feedback_for(saved.edits[0])
        assert note["kind"] == "Missed" and note["context"] == "before test"
        assert note["phrase"] == saved.edits[0].phrase == "some missed words"
        window.load(movie.source)
        window.items.setCurrentRow(0)
        def update(form):
            assert form.check.isChecked() and form.phrase.text() == note["phrase"]
            form.phrase.setText("updated")
            form.accept()
            return form.result()

        monkeypatch.setattr(feedback.EditDialog, "exec", update)
        window.select(400, 900)
        window.save.click()
        saved = Project.open(movie.source)
        assert len(saved.edits) == len(saved.notes) == 1
        assert saved.notes[0]["id"] == note["id"]
        assert saved.notes[0]["start"] == 400 and saved.notes[0]["phrase"] == "updated"
        window.items.setCurrentRow(0)
        def unflag(form):
            form.check.click()
            form.accept()
            return form.result()

        monkeypatch.setattr(feedback.EditDialog, "exec", unflag)
        window.save.click()
        assert not window.project.notes and len(window.project.edits) == 1
        window.undo.click()
        assert window.project.notes == saved.notes
        window.replace_queue([Suggestion("2000-2200:test", 1900, 2300, "test", "context")], set(), False)
        window.approve.click()
        window.items.setCurrentRow(1)
        def approved(form):
            assert form.check.isHidden()
            form.label.setText("Argument")
            form.accept()
            return form.result()

        monkeypatch.setattr(feedback.EditDialog, "exec", approved)
        window.save.click()
        assert window.project.notes[-1]["kind"] == "Confirmed"
        assert window.project.edits[1].label == "Argument"
    finally:
        window.close()
        app.processEvents()


def test_visual_missed_edit_and_legacy_link(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from editor import atomic_json
    import json
    app = QApplication.instance() or QApplication([])
    window = Window()
    try:
        window.load(movie.source)
        window.select(2000, 2400)
        window.action.setCurrentText("Blur")
        def submit(form):
            form.check.click()
            assert form.category.currentText() == "Nudity"
            form.category.setCurrentText("Violence")
            form.accept()
            return form.result()

        monkeypatch.setattr("main.EditDialog.exec", submit)
        window.save.click()
        data = json.loads(movie.file.read_text(encoding="utf8"))
        assert data["notes"][0]["category"] == data["notes"][0]["phrase"] == "Violence"
        del data["edits"][0]["feedback_id"]
        atomic_json(movie.file, data)
        window.load(movie.source)
        window.items.setCurrentRow(0)
        def reopen(form):
            assert form.check.isChecked()
            assert form.category.currentText() == "Violence"
            form.accept()
            return form.result()

        monkeypatch.setattr("main.EditDialog.exec", reopen)
        window.save.click()
        assert len(window.project.notes) == 1
        window.items.setCurrentRow(0)
        window.remove.click()
        assert not window.project.edits and not window.project.notes
    finally:
        window.close()
        app.processEvents()


def test_add_edit_dialog_cancel_and_save(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt, QTime, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialogButtonBox
    from main import QApplication, Window, EditDialog
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    opened = []

    def respond():
        dialog = app.activeModalWidget()
        if not isinstance(dialog, EditDialog):
            dialog.reject()
            return
        opened.append((dialog.times(), dialog.action.currentText(), dialog.phrase.isEnabled()))
        dialog.start.setTime(QTime.fromMSecsSinceStartOfDay(300))
        if len(opened) == 1:
            dialog.check.click()
            dialog.phrase.setText("cancelled")
            QTest.keyClick(dialog, Qt.Key_Escape)
        else:
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Save).click()

    try:
        window.load(movie.source)
        window.select(500, 900)
        QTimer.singleShot(0, respond)
        window.save.click()
        assert not movie.file.exists() and not window.undo_stack
        assert window.track.selection == (500, 900)
        QTimer.singleShot(0, respond)
        window.save.click()
        assert opened == [((500, 900), "Mute", False)] * 2
        saved = Project.open(movie.source)
        assert saved.edits == [Edit(300, 900, "Mute")] and not saved.notes
    finally:
        window.close()
        app.processEvents()


def test_edit_metadata_and_masking(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window, EditDialog
    from editor import EDIT_CATEGORIES, VISUAL_ACTIONS
    from PySide6.QtWidgets import QLineEdit
    app = QApplication.instance() or QApplication([])
    window = Window()
    try:
        window.load(movie.source)
        window.select(400, 1500)
        window.mask_words.click()

        def add(dialog):
            assert not dialog.category.isEditable()
            assert len(EDIT_CATEGORIES) == 14 and EDIT_CATEGORIES[-1] == "Other"
            dialog.category.setCurrentText("Bullying")
            for action in (*VISUAL_ACTIONS, "Mute"):
                dialog.action.setCurrentText(action)
                assert dialog.category.currentText() == "Bullying"
                assert tuple(dialog.category.itemText(i) for i in range(dialog.category.count())) == EDIT_CATEGORIES
            assert dialog.label.echoMode() == QLineEdit.Normal
            dialog.label.setText("Schoolyard fight")
            dialog.notes.setText("By the lockers")
            dialog.accept()
            return dialog.result()

        monkeypatch.setattr(EditDialog, "exec", add)
        window.commit()
        saved = Project.open(movie.source)
        assert not saved.notes and len(saved.edits) == 1
        edit = saved.edits[0]
        assert (edit.action, edit.category, edit.label, edit.notes) == (
            "Mute", "Bullying", "Schoolyard fight", "By the lockers")
        item = window.items.item(0)
        assert edit.label in item.text()
        assert all(t in item.toolTip() for t in ("Bullying", "00:00:00.400", "00:00:01.500", edit.notes))
        window.undo.click()
        assert not window.project.edits
        window.redo.click()
        window.new()

        def next_edit(dialog):
            assert dialog.category.currentText() == "Bullying"
            assert not dialog.label.text() and not dialog.notes.text()
            dialog.category.setCurrentText("Other")
            return False

        monkeypatch.setattr(EditDialog, "exec", next_edit)
        window.commit()
        assert window.preferences.value("lastEditCategory") == "Bullying"
        window.items.setCurrentRow(0)

        def update(dialog):
            assert dialog.label.text() == edit.label and dialog.notes.text() == edit.notes
            dialog.action.setCurrentText("Skip")
            dialog.category.setCurrentText("Language")
            assert dialog.notes.echoMode() == dialog.label.echoMode() == QLineEdit.Password
            dialog.label.setText("Name calling")
            dialog.accept()
            return dialog.result()

        monkeypatch.setattr(EditDialog, "exec", update)
        window.commit()
        item = window.items.item(0)
        assert "N*** *******" in item.text()
        assert edit.notes not in item.toolTip() and "calling" not in item.toolTip()
        window.mask_words.click()
        assert "Name calling" in item.text() and edit.notes in item.toolTip()
        assert not window.project.notes
    finally:
        window.close()
        app.processEvents()


def test_legacy_category_and_visual_label(movie):
    import json
    from benchmark import event
    from editor import atomic_json
    note = event(500, 800, "Wave", "Missed", "Gesture")
    movie.save([Edit(500, 800, "Pixelate", feedback_id=note["id"])], notes=[note])
    data = json.loads(movie.file.read_text(encoding="utf8"))
    for key in ("category", "label", "notes"):
        del data["edits"][0][key]
    atomic_json(movie.file, data)
    edit = Project.open(movie.source).edits[0]
    assert (edit.category, edit.label, edit.notes) == ("Offensive Gestures", "Wave", "")


def test_edits_loop_replaces_selected_edit_without_saving(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt, QTime
    from PySide6.QtTest import QTest
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    saved = [Edit(500, 1900, "Mute"), Edit(1200, 1600, "Blackout"), Edit(3000, 4200, "Skip")]
    movie.save(saved)
    window = Window()
    window.show()
    window.activateWindow()
    loop = window.loop

    def key(code):
        QTest.keyClick(window.focusWidget() or window, code)
        app.processEvents()

    try:
        window.load(movie.source)
        QTest.qWait(200)
        window.items.setCurrentRow(0)
        window.items.setFocus()
        key(Qt.Key_L)
        assert loop.active and window.player.isPlaying()
        wave = window.wave
        QTest.mousePress(wave, Qt.LeftButton, pos=QPoint(wave.x(500), 5))
        assert not window.player.isPlaying()
        QTest.mouseMove(wave, QPoint(wave.x(1000), 5))
        QTest.mouseRelease(wave, Qt.LeftButton, pos=QPoint(wave.x(1000), 5))
        assert window.player.isPlaying()
        window.player.setPosition(700)
        assert not window.audio.isMuted()
        window.player.setPosition(1350)
        assert window.audio.isMuted() and window.screen.currentWidget() == window.black
        key(Qt.Key_Q)
        assert not loop.proposed
        window.player.setPosition(1350)
        assert not window.audio.isMuted() and window.screen.currentWidget() == window.black
        key(Qt.Key_W)
        assert loop.proposed and not window.work
        window.end.setFocus()
        window.end.setTime(QTime.fromMSecsSinceStartOfDay(1700))
        window.items.setFocus()
        assert loop.ending == 3700 and window.player.isPlaying()
        for action in ("Blackout", "Blur", "Pixelate"):
            window.action.setCurrentText(action)
            window.player.setPosition(1100)
            assert not window.audio.isMuted()
            if action == "Blackout":
                assert window.screen.currentWidget() == window.black
            else:
                assert window.live_effect == action
        window.items.setCurrentRow(2)
        assert not loop.active and not window.player.isPlaying()
        window.select(3600, 4100)
        loop.button.click()
        assert loop.cuts == [(3600, 4100)]
        window.player.setPosition(3200)
        assert window.player.position() < 3600
        window.player.setPosition(3700)
        assert window.player.position() >= 4100
        key(Qt.Key_Q)
        assert not loop.cuts
        loop.context.setValue(1.0)
        assert not loop.proposed and (loop.starting, loop.ending) == (2600, 5100)
        window.player.setPosition(3700)
        assert window.player.position() < 4100
        key(Qt.Key_Escape)
        assert not loop.active and window.cuts == [(3000, 4200)]
        assert Project.open(movie.source).edits == saved and not window.undo_stack
    finally:
        window.close()
        app.processEvents()


def test_edits_loop_new_draft_and_render(movie):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from main import QApplication, Window
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    try:
        window.load(movie.source)
        QTest.qWait(150)
        window.new()
        window.select(900, 1700)
        window.loop.button.click()
        window.player.setPosition(1200)
        assert window.audio.isMuted() and window.review.isEnabled()
        window.review.click()
        for _ in range(200):
            QTest.qWait(20)
            if window.preview:
                break
        assert window.preview and not window.loop.active
        window.player.pause()
        pcm = ffmpeg("-ss", "1.2", "-i", window.clip, "-t", "0.1", "-f", "s16le", "-")
        assert max(map(abs, array("h", pcm))) < 10
        window.original()
        assert not window.review.isEnabled()
        assert not movie.file.exists() and window.track.selection == (900, 1700)
    finally:
        window.close()
        app.processEvents()
