import os
import subprocess

import speech
from editor import atomic_json
from transcript_search import Transcript


def test_phrases_and_masking():
    t = Transcript([("Don't", 100, 300), ("STOP!", 400, 700),
                    ("Don't stop, stop.", 1200, 1500), ("the show", 6000, 7000)],
                   8000, ["stop"])
    hits = list(t.results("dont Stop"))
    assert [ms for ms, _, _ in hits] == [100, 1200]
    assert "stop" not in hits[0][1].lower() and "s***" in hits[0][1]
    assert [ms for ms, _, _ in t.results("stop")] == [400, 1200, 1200]
    assert not list(t.results("stop the"))
    assert not list(t.results("shou"))
    assert list(t.results("shou", True))[0][2]
    assert list(t.results("show", True))[0][2] is False


def test_find_dialogue(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from main import QApplication, Window, TranscriptSearch

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")
    source = tmp_path / "movie.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                           "color=white:s=320x180:d=8", "-c:v", "libx264", source])
    window = Window()
    window.show()
    try:
        window.load(source)
        QTest.qWait(100)
        dialog = TranscriptSearch(window)
        assert "Scan language" in dialog.status.text()
        dialog.close()
        atomic_json(speech.transcript_file(source), dict(source=speech.fingerprint(source),
                    words=[["Hi", 500, 700], ["hi!", 3900, 4100]]))
        source.with_suffix(".srt").write_text("1\n00:00:02,000 --> 00:00:03,000\nHello again\n")
        window.search_cues = [("Hello again", 2300, 3300)]
        dialog = TranscriptSearch(window)
        dialog.tracks.setCurrentIndex(1)
        dialog.query.setText("hello")
        assert dialog.results.item(0).data(Qt.UserRole) == 2300
        dialog.tracks.setCurrentIndex(2)
        assert dialog.results.item(0).data(Qt.UserRole) == 2000
        dialog.close()

        selection = window.track.selection
        def choose():
            search = app.activeModalWidget()
            if search:
                try:
                    QTest.keyClicks(search.query, "hi")
                    QTest.keyClick(search.query, Qt.Key_Down)
                    QTest.keyClick(search.query, Qt.Key_Return)
                finally:
                    if search.isVisible():
                        search.reject()
        QTimer.singleShot(50, choose)
        QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
        QTest.qWait(100)
        assert window.player.position() == 3900
        assert not window.player.isPlaying()
        assert window.track.selection == selection
        assert not window.project.file.exists()
        dialog = TranscriptSearch(window)
        assert dialog.query.text() == "hi" and dialog.results.currentRow() == 1
        dialog.results.itemClicked.emit(dialog.results.item(0))
        assert dialog.target == 500
    finally:
        window.close()
