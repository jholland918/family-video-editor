import os
import subprocess
from array import array

import pytest

from editor import Edit, Project, render_args


def ffmpeg(*args):
    return subprocess.check_output(["ffmpeg", "-v", "error", *args])


@pytest.fixture
def movie(tmp_path):
    source = tmp_path / "sample movie.mp4"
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


def test_window(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window, QMessageBox
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[-1]))
    window = Window()
    window.show()
    window.load(movie.source)
    window.select(3000, 4000)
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
    silent.save([Edit(200, 500, "Blackout")])
    dest = path.with_name("hidden.mp4")
    ffmpeg(*render_args(silent, dest))
    assert not Project.open(dest).audio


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
        window.save.click()
        saved = Project.open(movie.source)
        assert saved.edits == [manual, Edit(950, 1820, "Mute")]
        assert len(saved.pending) == 1
        window.load(movie.source)
        window.tabs.setCurrentIndex(1)
        window.remove.click()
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
