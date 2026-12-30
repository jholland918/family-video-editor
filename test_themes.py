import os
import subprocess

import pytest

import speech
import themes
from editor import Edit, Project, atomic_json

SETTINGS = dict(model="test", levels={"Bullying": "Standard", "Custom": "Off"}, instructions="")
HIT = dict(category="Bullying", severity="Moderate", ids=[2], uncertain=False,
           explanation="Someone demands money.")


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(themes, "SETTINGS", tmp_path / "themes.local.json")
    monkeypatch.setattr(themes, "models", lambda: {"test": "digest"})
    monkeypatch.setattr(themes, "api", lambda *args: {})
    path = tmp_path / "movie.mp4"
    path.touch()
    return path


def mock_reply(model, prompt, data, schema):
    if "dialogue" in data:
        return dict(summary="School", findings=[HIT, dict(HIT, ids=[999])])
    return dict(themes=[dict(category="Bullying", central=False, summary="A child is threatened.")])


def test_evidence_and_cache(source, monkeypatch):
    source.with_suffix(".srt").write_text(
        "1\n00:00:00,100 --> 00:00:01,000\nHello\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nGive me your money.")
    calls = []

    def run(settings):
        themes.scan(source, 5000, str(source.with_suffix(".srt")), settings, calls.append)
        return themes.read_json(source.with_suffix(".themes.json"))

    monkeypatch.setattr(themes, "ask", mock_reply)
    report = run(SETTINGS)
    assert report["dropped"] == 1
    finding, = report["findings"]
    assert (finding["start"], finding["end"], finding["dialogue"]) == (3000, 4000, "Give me your money.")
    assert not source.with_suffix(".family.json").exists()
    assert run(SETTINGS) == report
    assert calls[-1].startswith("Reused")
    assert not run(dict(SETTINGS, levels={"Bullying": "Strong only"}))["findings"]
    monkeypatch.setattr(themes, "api", lambda *args: {"remote_model": "remote"})
    with pytest.raises(ValueError, match="local"):
        run(SETTINGS)


def test_overlap():
    rows = themes.segments([(str(k), k*5000, k*5000+2000) for k in range(55)], 300000)
    first, second = themes.windows(rows)
    assert 48 in first and 48 in second
    result, = themes.consolidate([dict(HIT, ids=[47, 48]), dict(HIT, ids=[48, 49])], rows)
    assert result["ids"] == [47, 48, 49]
    assert result["dialogue"] == "46 … 47 … 48"


def test_report_edit(source, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTimer
    from main import QApplication, Window, ThemeDialog

    monkeypatch.setattr("main.PREFERENCES", source.with_suffix(".ini"))
    monkeypatch.setattr(ThemeDialog, "refresh_models", lambda self: None)
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                           "color=white:s=320x180:d=7", "-c:v", "libx264", source])
    atomic_json(speech.transcript_file(source), dict(source=speech.fingerprint(source),
                words=[["Hello", 100, 500], ["secret", 3000, 4000]]))
    monkeypatch.setattr(themes, "ask", mock_reply)
    themes.scan(source, 7000, speech.MODEL, SETTINGS, print)
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.load(source)
    original = Edit(200, 500, "Blackout")
    window.persist(original)
    window.items.setCurrentRow(0)
    window.mask_words.setChecked(True)
    dialog = ThemeDialog(window)
    assert "secret" not in dialog.text.toPlainText()
    dialog.reveal.setChecked(True)
    assert "secret" not in dialog.text.toPlainText()
    dialog.masked = False
    dialog.list.setCurrentRow(-1)
    assert "secret" not in dialog.text.toPlainText()
    dialog.list.setCurrentRow(0)
    assert "secret" in dialog.text.toPlainText()
    dialog.masked = True
    dialog.dismiss.click()
    assert not dialog.visible
    dialog.dismissed.click()
    dialog.dismiss.click()
    assert dialog.current()["state"] == "New"
    QTimer.singleShot(0, lambda: app.activeModalWidget().reject())
    dialog.create_edit()
    assert window.project.edits == [original]
    QTimer.singleShot(0, lambda: app.activeModalWidget().accept())
    dialog.create_edit()
    a, b = Project.open(source).edits
    assert a == original and b == Edit(3000, 4000, "Skip") and b.label == "Bullying"
    assert not b.notes
    assert dialog.current()["state"] == "Reviewed"
    dialog.close()
    window.close()


def test_bad_citations_and_disabled_themes(monkeypatch):
    rows = {2: ["dialogue", 100, 900]}
    cases = [dict(HIT, ids=ids) for ids in ([], [False], ["2"], [2, 7], [1.0])]
    cases.extend([{}, dict(HIT, category="Custom"), dict(HIT, severity="unknown")])
    monkeypatch.setattr(themes, "ask", lambda *args: dict(summary="Test", findings=cases))
    _, hits, dropped = themes.analyze("test", rows, {"Bullying": "Standard"}, "")
    assert hits == [] and dropped == len(cases)


def test_trial_window_and_failure_keeps_report(source, monkeypatch):
    words = [["early", 1000, 2000], ["middle", 70000, 71000], ["late", 320000, 321000]]
    atomic_json(speech.transcript_file(source), dict(source=speech.fingerprint(source), words=words))
    assert themes.excerpt(source, 60000, speech.MODEL) == {1: words[1]}
    monkeypatch.setattr(themes, "ask", mock_reply)
    themes.scan(source, 350000, speech.MODEL, SETTINGS, print)
    path = source.with_suffix(".themes.json")
    saved = path.read_bytes()
    monkeypatch.setattr(themes, "ask", lambda *args: dict(findings=None))
    with pytest.raises(ValueError):
        themes.scan(source, 350000, speech.MODEL, SETTINGS, print, force=True)
    assert path.read_bytes() == saved
    source.write_bytes(b"changed")
    assert not themes.saved_report(source, 350000)
