import json
import os

import pytest

import benchmark
import captions
import speech
import speech_models as models
import visual
from editor import Edit, Project, atomic_json


@pytest.fixture
def project(tmp_path):
    source = tmp_path / "movie.mp4"
    source.write_bytes(b"test")
    return Project(source, 60000, True, [])


def test_model_and_sampling_caches(project):
    source = project.source
    assert speech.transcript_file(source) == source.with_suffix(".transcript.json")
    for name in models.REPOS:
        atomic_json(speech.transcript_file(source, name),
                    dict(source=speech.fingerprint(source, name), words=[[name, 0, 100]]))
    for name in models.REPOS:
        assert speech.cached_words(source, name) == [[name, 0, 100]]
    atomic_json(source.with_suffix(".visual.json"),
                dict(source=visual.identity(source, 4), hits=[[4, "BUTTOCKS_EXPOSED", 0.8]]))
    for fps in (1, 2):
        atomic_json(visual.cache_file(source, fps),
                    dict(source=visual.identity(source, fps), hits=[[fps, "BUTTOCKS_EXPOSED", 0.7]]))
    for fps in (4, 1, 2, 4):
        assert visual.cached_hits(source, fps)[0][0] == fps
    source.write_bytes(b"changed movie")
    assert all(speech.cached_words(source, n) is None for n in models.REPOS)
    assert all(visual.cached_hits(source, rate) is None for rate in (1, 2, 4))


def test_aliases_and_neighbor_limit():
    words = [["A", 100, 480], ["colour!", 500, 600], ["here", 630, 850],
             ["colorful", 900, 1000], ["light", 1200, 1400], ["blue", 1420, 1500]]
    settings = dict(words=["color | colour | light blue"], padding=100, timing="limit")
    matches = speech.match(words, settings, 2000, [], set())
    assert [(m.phrase, m.start, m.end) for m in matches] == [
        ("color", 480, 630), ("color", 1100, 1600)]
    assert "[colour]" in matches[0].context
    tail = speech.match(words, dict(settings, timing="tail"), 2000, [], set())
    assert (tail[0].start, tail[0].end) == (450, 750)
    assert speech.match(words, dict(settings, timing="fixed"), 2000, [], set())[0].start == 400


@pytest.mark.parametrize("spoken_index", [0, 1])
def test_repeated_caption(project, spoken_index):
    cues = [("What the hell? Get the hell out of here!", 1000, 5500)]
    all_words = [[word, 1000+500*i, 1450+500*i]
                 for i, word in enumerate("what the hell get the hell out of here".split())]
    missing_index = [5, 2][spoken_index]
    missing = all_words.pop(missing_index)
    settings = dict(words=["hell"], padding=0)
    recognized = speech.match(all_words, settings, 60000, [], set())
    results = captions.supplement(recognized, cues, settings, project, set(), all_words)
    assert len(results) == 2
    proposal = next(m for m in results if m.key.startswith("cue:"))
    assert proposal.start <= missing[1] < proposal.end
    assert proposal.end-proposal.start < 800
    assert "Estimated" in proposal.context
    assert captions.supplement([], cues, settings, project, {proposal.key}, all_words) == []


def test_subtitle_only_and_covered_occurrences(project):
    settings = dict(words=["test"], padding=0)
    cues = [("test test", 1000, 2000)]
    results = captions.supplement([], cues, settings, project, set())
    assert [(m.start, m.end) for m in results] == [(1000, 1500), (1500, 2000)]
    assert results[0].key != results[1].key
    project.edits = [Edit(1000, 1500, "Mute")]
    assert captions.supplement([], cues, settings, project, set()) == results[1:]
    project.edits = []
    assert not captions.supplement([], cues, settings, project, {"subtitle:1000-2000:test"})


def test_offset_and_fallback(project):
    cues = [("look over there", 5000, 6200), ("hello to you", 11000, 12000),
            ("take a seat", 16000, 18000), ("try this now", 23000, 24000)]
    words = [[word, a+offset+200*i, a+offset+200*i+190]
             for (text, a, _), offset in zip(cues, (2000, 1900, 2000, -3000))
             for i, word in enumerate(text.split())]
    assert captions.estimate_offset(cues, words) == 2000
    assert captions.estimate_offset(cues[:2], words) == 0
    matches = captions.supplement([], [("a test phrase", 1000, 3000)],
                                  dict(words=["test"], padding=0), project, set(), words, 2000)
    assert [(m.start, m.end) for m in matches] == [(3000, 5000)]


def test_comparison_cases(project, monkeypatch):
    ref = benchmark.new_reference(project)
    ref.update(words=["color | colour"], events=[benchmark.event(300, 600, "color")],
               ranges=[[0, 1000]])
    benchmark.save_reference(project, ref)
    calls = []

    def scan(project, ranges, name):
        calls.append(name)
        return [["the", 50, 275], ["colour", 300, 600], ["wheel", 625, 900]]

    monkeypatch.setattr(benchmark, "scan", scan)
    benchmark.run(project, [100], list(models.REPOS), ["fixed", "limit"])
    runs = [json.loads(path.read_text()) for path in benchmark.results_dir(project).glob("*.json")]
    assert calls == list(models.REPOS)
    assert len(runs) == 8
    for run in runs:
        assert run["stats"]["recall"] == 1
        assert run["stats"]["excess_ms"] == (50 if run["settings"]["timing"] == "limit" else 200)


def test_source_reset_defers_audio_changes(project, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from PySide6.QtCore import QUrl
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.project = project
    changes = []
    try:
        with monkeypatch.context() as patch:
            patch.setattr(window, "apply_edits", changes.append)
            patch.setattr(window.player, "setSource", lambda url: window.position(0))
            window.set_media_source(QUrl())
            assert changes == []
            window.position(100)
            assert changes == [100]
    finally:
        window.close()
        app.processEvents()


def test_model_controls(project, monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from main import QApplication, Window
    from model_dialog import ModelDialog
    import filters
    monkeypatch.setattr(filters, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(models, "ROOT", tmp_path / ".models")
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.project = project
    try:
        dialog = filters.Filters(window)
        dialog.model.setCurrentText("large-v3-turbo")
        dialog.timing.setCurrentIndex(1)
        dialog.words.setPlainText("color | colour")
        dialog.accept()
        reopened = filters.Filters(window)
        assert reopened.model.currentText() == "large-v3-turbo"
        assert reopened.timing.currentData() == "limit"
        assert reopened.capture()["words"] == ["color | colour"]
        manager = ModelDialog(reopened, "large-v3-turbo")
        assert manager.install.isEnabled() and not manager.remove.isEnabled()
        name = manager.selected()
        folder = models.folder(name)
        (folder / "refs").mkdir(parents=True)
        (folder / "refs/main").write_text("sample")
        files = folder / "snapshots/sample"
        files.mkdir(parents=True)
        for file in ("model.bin", "tokenizer.json", "vocabulary.json", "config.json"):
            (files / file).write_text("x")
        manager.refresh()
        assert not manager.install.isEnabled() and manager.remove.isEnabled()
        with pytest.raises(ValueError):
            models.remove("../bad")
        models.remove(name)
        assert not folder.exists() and project.source.exists()
        manager.show()
        manager.close_button.click()
        assert not manager.isVisible()
    finally:
        window.close()
        app.processEvents()
