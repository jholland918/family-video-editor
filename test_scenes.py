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
    rows = [scenes.Scene("Unknown", checked=True), scenes.Scene("Opening", 0, 3000)]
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
    from main import QApplication, Window, Qt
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
    dialog.table.item(0, 0).setCheckState(Qt.Checked)
    dialog.table.item(0, 1).setText("New label")
    dialog.table.item(0, 2).setText("00:08")
    dialog.table.setCurrentCell(2, 1)
    dialog.remove.click()
    assert not window.project.file.exists()
    dialog.save.click()
    assert dialog.result() == dialog.DialogCode.Accepted
    entries = scenes.load(window.project)
    assert entries == [scenes.Scene("New label", 8000, None, "00:09 Opening", True),
                       scenes.Scene("Missing", original="Missing")]
    reopened = SceneChecklist(window, entries)
    assert reopened.table.item(0, 0).checkState() == Qt.Checked
    assert reopened.table.item(0, 2).text() == "00:00:08"
    assert reopened.original.toPlainText() == "00:09 Opening"
    reopened.close()
    window.close()
