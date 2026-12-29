import json
import os
import subprocess
from types import SimpleNamespace

import pytest

import benchmark as bench
from editor import Project, Edit, Suggestion


@pytest.fixture
def movie(tmp_path):
    path = tmp_path / "test clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=160x90:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264",
                    "-c:a", "aac", path], check=True)
    return Project.open(path)


def reference(movie):
    ref = bench.new_reference(movie)
    ref.update(ranges=[[200, 2500], [2200, 3500]], words=["test", "wrong", "allowed"],
               events=[bench.event(500, 750, "test"), bench.event(780, 950, "test", "Missed"),
                       bench.event(1800, 2000, "allowed", "Intentional exception"),
                       bench.event(2400, 2600, "wrong", "False alarm"),
                       bench.event(2800, 3000, "test", category="Other visual"),
                       bench.event(4000, 4500, "test")])
    return ref


def test_one_to_one_and_timing(movie):
    ref = reference(movie)
    words = [["test", 0, 100], ["Test!", 520, 700], ["allowed", 1800, 2000],
             ["wrong", 2400, 2600], ["test", 4100, 4400]]
    stats, rows = bench.evaluate(ref, words, 0)
    assert stats["verified_ms"] == 3300 and not stats["full_movie"]
    assert stats["hits"] == stats["misses"] == stats["false_alarms"] == stats["exceptions"] == 1
    assert stats["recall"] == stats["precision"] == 0.5
    assert stats["false_per_hour"] == pytest.approx(3600000 / 3300)
    assert stats["uncovered_ms"] == 240 and stats["excess_ms"] == 200
    assert rows[0]["start_error"] == 20 and rows[0]["end_error"] == -50
    assert rows[1]["status"] == "Missed"
    padded, _ = bench.evaluate(ref, words, 250)
    assert padded["misses"] == 1 and padded["uncovered_ms"] == 0
    assert padded["excess_ms"] == 960
    words.insert(2, ["test", 780, 950])
    assert bench.evaluate(ref, words, 0)[0]["hits"] == 2


def test_reference_scope(movie):
    ref = reference(movie)
    ref["ranges"] = []
    with pytest.raises(ValueError):
        bench.evaluate(ref, [], 0)
    ref["ranges"] = [[580, 3300]]
    with pytest.raises(ValueError):
        bench.save_reference(movie, ref)
    ref["ranges"] = [[0, 6000]]
    saved = bench.save_reference(movie, ref)
    assert bench.read_reference(movie) == saved
    assert bench.save_reference(movie, saved) == saved
    assert bench.evaluate(saved, [], 0)[0]["full_movie"]
    saved["events"] = []
    stats, _ = bench.evaluate(saved, [], 0)
    assert stats["precision"] is None and stats["recall"] is None
    assert bench.save_reference(movie, saved)["revision"] != saved["revision"]


def test_runner_and_comparison(movie, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from workbench import Workbench
    from PySide6.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    movie.save([Edit(100, 5000, "Mute")])
    movie.source.with_suffix(".transcript.json").write_text("unchanged")
    original = {p: p.read_bytes() for p in movie.source.parent.iterdir()}
    bench.save_reference(movie, reference(movie))
    calls = []
    monkeypatch.setattr(bench.speech, "load_model", lambda device, name: calls.append(device))

    def recognize(model, source):
        assert source.is_file()
        return [SimpleNamespace(words=[SimpleNamespace(start=0.32, end=0.5, word="test")])]

    monkeypatch.setattr(bench.speech, "recognize", recognize)
    bench.run(Project.open(movie.source, load_edits=False), [0, 100])
    assert calls == ["cpu"]
    paths = list(bench.results_dir(movie).glob("*.json"))
    assert len(paths) == 2
    for path in paths:
        run = json.loads(path.read_text())
        assert run["stats"]["hits"] == 1
        assert run["rows"][0]["found"]["start"] == 520 - run["settings"]["padding"]
        assert run["packages"]["faster-whisper"] and run["hardware"]
    window = Window()
    window.load(movie.source)
    d = Workbench(window, window.project, (0, 1000))
    d.show()
    try:
        d.tabs.setCurrentIndex(1)
        assert d.results.rowCount() == 2
        d.diffs.setChecked(True)
        assert d.results.rowCount() == 1
        d.timer_clicked()
        QTest.qWait(40)
        d.timer_clicked()
        assert json.loads(d.pickers[0].currentData().read_text())["review_seconds"] > 0
        d.listen(0)
        for _ in range(120):
            QTest.qWait(25)
            if d.audio.duration() > 0:
                break
        assert d.audio.duration() > 0
        d.jump()
        assert window.track.selection == (500, 750)
        assert all(path.read_bytes() == content for path, content in original.items())
    finally:
        d.close()
        window.close()
        app.processEvents()


def test_feedback_and_undo(movie, monkeypatch, tmp_path):
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window, EventDialog
    from workbench import Workbench
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.load(movie.source)

    def submit(dialog):
        if dialog.rejecting:
            assert [dialog.kind.itemText(i) for i in range(dialog.kind.count())] == [
                "No reason", "False alarm", "Intentional exception"]
            assert dialog.phrase.isHidden()
            dialog.kind.setCurrentText("False alarm")
            assert not dialog.phrase.isHidden()
        dialog.accept()
        return True

    monkeypatch.setattr(EventDialog, "exec", submit)
    try:
        window.select(100, 500)
        assert window.review_bar.isHidden()
        def add(form):
            form.check.click()
            form.phrase.setText("test")
            form.accept()
            return form.result()

        monkeypatch.setattr("main.EditDialog.exec", add)
        window.save.click()
        assert window.project.notes[0]["kind"] == "Missed"
        assert window.project.edits == [Edit(100, 500, "Mute")]
        window.undo.click()
        assert not window.project.edits and not window.project.notes
        window.redo.click()
        window.replace_queue([Suggestion("1500-1800:test", 1400, 1900, "test", "context"),
                              Suggestion("2200-2300:test", 2100, 2400, "test", "context")], set(), False)
        assert window.save.isHidden() and not window.review_bar.isHidden()
        window.reject.click()
        window.approve.click()
        assert window.review_bar.isHidden() and not window.save.isHidden()
        notes = Project.open(movie.source).notes
        assert [e["kind"] for e in notes] == ["Missed", "False alarm", "Confirmed"]
        assert notes[-1]["start"] == 2200
        d = Workbench(window, window.project, (0, 3500))
        assert d.ref["ranges"] == [] and len(d.ref["events"]) == 3
        d.mark()
        assert d.save()
        d.close()
        d = Workbench(window, window.project, (0, 3500))
        assert not d.dirty and len(d.ref["events"]) == 3
        d.close()
    finally:
        window.close()
        app.processEvents()
