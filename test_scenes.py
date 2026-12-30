import os

import pytest

from editor import Project
import scenes


def test_paste_movie_list():
    entries = scenes.parse_list("""
    Approximate locations in a 142 minute movie:

    - **Pirate town:** **~38:25**. Look for the entrance.
    - **Removing the hook:** Just a moment later, around **~39–41 minutes**, on the ship.
    - **Mermaids:** Roughly **~49–53 minutes** (after the plank).
    - **Flowers:** Roughly **~56–60 minutes**.
    - **Sword fight:** Roughly **~1:02–1:07**.
    - No known time
    """)
    assert [e.label for e in entries] == ["Pirate town", "Removing the hook", "Mermaids",
                                           "Flowers", "Sword fight", "No known time"]
    assert [(e.start, e.end) for e in entries] == [
        (2305000, None), (2340000, 2460000), (2940000, 3180000),
        (3360000, 3600000), (3720000, 4020000), (None, None)]
    assert "ship" in entries[1].original


def test_plain_lines():
    entries = scenes.parse_list("00:05 - 00:10 Opening\n1:02:30.500   Sword fight\nUnknown scene")
    assert [(e.label, e.start, e.end) for e in entries] == [
        ("Opening", 5000, 10000), ("Sword fight", 3750500, None), ("Unknown scene", None, None)]
    assert scenes.parse_list("01:02–01:07 First minute")[0].start == 62000
    assert scenes.parse_clock("62:30") == 3750000
    for value in [0, 1000, 3760100, 8459999, None]:
        assert scenes.parse_clock(scenes.stamp(value)) == value
    for invalid in ["10:68", "80", "1:65:00", "12:"]:
        with pytest.raises(ValueError):
            scenes.parse_clock(invalid)


def test_independent_storage(tmp_path):
    project = Project(tmp_path / "movie.mp4", 90000, True, [])
    rows = [scenes.Scene("Unknown", status="Found"), scenes.Scene("Opening", 0, 3000)]
    assert scenes.load(project) == []
    scenes.save(project, rows)
    assert not project.file.exists()
    project.save([])
    assert scenes.load(project) == rows
    for bad in [scenes.Scene("Bad", 3000, 1000), scenes.Scene("Bad", None, 400),
                scenes.Scene("Bad", 90000), scenes.Scene("Bad", 15000, 91000)]:
        with pytest.raises(ValueError):
            scenes.save(project, [bad])
    assert scenes.load(project) == rows
    project.duration += 1
    with pytest.raises(ValueError):
        scenes.load(project)


def test_checklist_dialog(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from scene_dialog import SceneChecklist
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")
    window = Window()
    window.project = Project(tmp_path / "test.mp4", 100000, True, [])
    dialog = SceneChecklist(window, [])
    dialog.show()
    dialog.paste.setPlainText("1. 00:09 Opening\n2. Missing\n3. Remove")
    assert not dialog.save.isEnabled()
    dialog.add.click()
    assert dialog.table.rowCount() == 3 and dialog.save.isEnabled()
    dialog.table.cellWidget(0, 0).setCurrentText("Found")
    dialog.table.item(0, 1).setText("New label")
    dialog.table.item(0, 2).setText("00:08")
    dialog.table.setCurrentCell(2, 1)
    dialog.remove.click()
    assert not window.project.file.exists()
    dialog.save.click()
    assert dialog.result() == dialog.DialogCode.Accepted
    entries = scenes.load(window.project)
    assert entries == [scenes.Scene("New label", 8000, None, "00:09 Opening", "Found"),
                       scenes.Scene("Missing", original="Missing")]
    reopened = SceneChecklist(window, entries)
    assert reopened.table.cellWidget(0, 0).currentText() == "Found"
    assert reopened.table.item(0, 2).text() == "00:00:08"
    assert reopened.original.toPlainText() == "00:09 Opening"
    reopened.close()
    window.close()


def test_previous_checklist(tmp_path):
    project = Project(tmp_path / "movie.mp4", 800000, True, [])
    from editor import atomic_json
    atomic_json(project.source.with_suffix(".scenes.json"), dict(
        version=1, source="movie.mp4", duration=800000,
        scenes=[dict(label="A", checked=True), dict(label="B", checked=False)]))
    rows = scenes.load(project)
    assert [r.status for r in rows] == ["Found", "Still looking"]
    rows[1].status = "Dismissed"
    scenes.save(project, rows)
    assert scenes.load(project) == rows
    assert scenes.Scene("Point", 120000).window(800000) == (60000, 180000)
    assert scenes.Scene("Late", 790000).window(800000) == (730000, 800000)


def test_scene_navigation(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import subprocess
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from main import QApplication, Window
    from editor import Edit, Suggestion

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")
    source = tmp_path / "movie.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                           "color=s=160x90:d=380:r=1", "-f", "lavfi", "-i",
                           "anullsrc=r=8000:cl=mono:d=380", "-c:v", "libx264", "-c:a", "aac", source])
    project = Project.open(source)
    project.save([Edit(500, 1000, "Mute")], [Suggestion("test", 2000, 2500, "hello", "hi")])
    saved = project.file.read_bytes()
    entries = [scenes.Scene("Range", 70000, 190000), scenes.Scene("Point", 200000),
               scenes.Scene("Untimed"), scenes.Scene("Long", 10000, 360000)]
    scenes.save(project, entries)
    window = Window()
    window.show()
    try:
        window.load(source)
        QTest.qWait(150)
        window.tabs.setCurrentIndex(1)
        assert window.reviewing
        QTimer.singleShot(30, lambda: app.activeModalWidget().jump.click())
        window.checklist.click()
        bar = window.scene_bar
        assert bar.isVisible() and not window.reviewing and window.items.currentRow() == -1
        assert window.player.position() == 70000 and not window.player.isPlaying()
        assert (window.wave.start, window.wave.length) == (70000, 120000)
        assert window.track.scene_window == (70000, 190000)
        bar.mark(1)
        bar.next.click()
        assert window.player.position() == 200000 and window.wave.start == 140000
        window.select(218000, 221000)
        window.seek(220000)
        bar.jump.click()
        assert window.player.position() == 200000
        assert window.track.selection == (218000, 221000)
        bar.next.click()
        assert window.player.position() == 200000 and not bar.jump.isEnabled()
        assert window.track.scene_window is None and not bar.thumbnails.isEnabled()
        bar.mark(2)
        bar.next.click()
        assert window.wave.length == 350000 and window.wave.start == 10000
        assert window.zoom.currentText() == "Scene"
        for _ in range(100):
            if window.wave.samples:
                break
            QTest.qWait(30)
        assert 0 < len(window.wave.samples) <= 1200000
        assert [s.status for s in scenes.load(project)] == [
            "Found", "Still looking", "Dismissed", "Still looking"]
        bar.previous.click()
        assert bar.status.currentText() == "Dismissed"
        bar.finish()
        assert window.zoom.currentData() == 12000 and window.zoom.count() == 8
        assert window.track.scene_window is None and not bar.isVisible()
        assert project.file.read_bytes() == saved and not window.undo_stack
    finally:
        window.close()


def test_thumbnail_browser(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import subprocess
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from main import QApplication, Window, Qt
    from thumbnails import ThumbnailBrowser, SIZE

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("main.PREFERENCES", tmp_path / "playback.ini")
    source = tmp_path / "colour changes.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                           "color=red:s=320x180:d=22:r=5", "-vf",
                           "drawbox=color=blue:t=fill:enable='gte(t,10)'", "-c:v", "libx264", source])
    window = Window()
    window.show()
    window.load(source)
    bar = window.scene_bar
    entry = scenes.Scene("Two colours", 2000, 17500)
    bar.begin([entry], 0)
    window.select(5000, 6100)
    try:
        QTest.qWait(100)
        assert not window.findChildren(ThumbnailBrowser)
        assert bar.thumbnails.isEnabled()
        dialog = ThumbnailBrowser(window, entry)
        dialog.show()
        assert list(dialog.times) == [2000, 12000]
        assert [dialog.interval.itemData(i) for i in range(5)] == [1, 5, 10, 15, 30]
        dialog.interval.setCurrentIndex(0)
        assert len(dialog.times) == 12 and dialog.page.maximum() == 2
        dialog.next.click()
        assert list(dialog.times) == [14000, 15000, 16000, 17000]
        assert dialog.tiles[4].isHidden()
        dialog.previous.click()
        dialog.interval.setCurrentIndex(2)
        for _ in range(150):
            if dialog.tiles[1].isEnabled():
                break
            QTest.qWait(30)
        assert not dialog.failures and dialog.tiles[1].isEnabled()
        first, second = [tile.icon().pixmap(SIZE).toImage().pixelColor(80, 50)
                         for tile in dialog.tiles[:2]]
        assert first.red() > 220 and second.blue() > 220
        dialog.interval.setCurrentIndex(1)
        QTest.keyClick(dialog, Qt.Key_Escape)
        assert dialog.worker is None and dialog.target is None

        def pick():
            browser = app.activeModalWidget()
            if not isinstance(browser, ThumbnailBrowser):
                return
            if browser.tiles[2].isEnabled():
                browser.tiles[2].click()
            elif browser.failures:
                browser.reject()
            else:
                QTimer.singleShot(30, pick)

        QTimer.singleShot(30, pick)
        timer = QTimer(window)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: app.activeModalWidget().reject())
        timer.start(6000)
        bar.thumbnails.click()
        timer.stop()
        assert window.player.position() == 12000 and not window.player.isPlaying()
        assert window.track.selection == (5000, 6100)
        assert not window.project.file.exists() and bar.entries == [entry]
        assert not list(tmp_path.glob("*.png"))
    finally:
        window.close()
