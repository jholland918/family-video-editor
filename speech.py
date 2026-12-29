"""Local English transcription worker and dictionary matching. No Qt dependency."""
import json
import re
import sys
from pathlib import Path

import speech_models as models
from editor import Suggestion, atomic_json

ROOT = Path(__file__).resolve().parent
MODEL = models.DEFAULT
SETTINGS = ROOT / "filters.local.json"
TIMINGS = {"fixed": "Fixed", "limit": "Limit at words", "tail": "Favor ending"}
DEFAULTS = {
    "words": ["ass", "asshole", "assholes", "bastard", "bitch", "bitches", "bullshit",
              "crap", "damn", "dammit", "dick", "fuck", "fucked", "fucker", "fucking",
              "goddamn", "god damn", "hell", "motherfucker", "piss", "shit", "shitty",
              "son of a bitch"],
    "padding": 100,
}


def transcript_file(source, model=MODEL):
    if model not in models.REPOS:
        raise ValueError(f"Unknown speech model: {model}")
    suffix = "" if model == MODEL else "." + model
    return source.with_suffix(suffix + ".transcript.json")


def fingerprint(source, model=MODEL):
    stat = source.stat()
    return [model, source.name, stat.st_size, stat.st_mtime_ns, 1]


def cached_words(source, model=MODEL):
    try:
        data = json.loads(transcript_file(source, model).read_text(encoding="utf8"))
        if data["source"] == fingerprint(source, model):
            words = data["words"]
            if isinstance(words, list) and all(
                isinstance(text, str) and type(a) is int and type(b) is int and 0 <= a <= b
                for text, a, b in words
            ):
                return words
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        pass
    return None


def tokens(text):
    return re.findall(r"\w+", text.casefold().replace("’", "").replace("'", ""))


def families(entries):
    # The first spelling is the canonical label. Expansions are always explicit.
    lookup = {}
    for entry in entries:
        variations = [parts for part in entry.split("|") if (parts := tuple(tokens(part)))]
        for variant in variations:
            lookup.setdefault(variant, variations[0])
    return lookup


def occurrences(items, lookup):
    phrases = {}
    for parts in lookup:
        phrases.setdefault(parts[0], []).append(parts)
    i = 0
    while i < len(items):
        best = ()
        for parts in phrases.get(items[i][0], []):
            group = items[i:i+len(parts)]
            if (len(parts) > len(best) and tuple(w[0] for w in group) == parts
                    and all(y[1] - x[2] <= 800 for x, y in zip(group, group[1:]))):
                best = parts
        if best:
            yield i, i + len(best), " ".join(lookup[best])
        i += len(best) or 1


def padded(start, end, settings, duration, previous=None, following=None):
    padding = settings["padding"]
    timing = settings.get("timing", "fixed")
    shift = padding // 2 if timing == "tail" else 0
    a = max(0, start-padding+shift)
    b = min(duration, max(start+1, end)+padding+shift)
    if timing != "limit":
        return a, b
    if previous is not None:
        a = max(a, min(previous, start))
    if following is not None:
        b = min(b, max(end, start+1, following))
    return a, b


def match(words, settings, duration, edits, reviewed):
    items = [(token, a, b) for word, a, b in words for token in tokens(word)]
    lookup = families(settings["words"])
    result = []
    for i, j, phrase in occurrences(items, lookup):
        start, end = items[i][1], items[j-1][2]
        key = f"{start}-{end}:{phrase}"
        before = " ".join(w[0] for w in items[max(0, i-5):i])
        after = " ".join(w[0] for w in items[j:j+5])
        actual = " ".join(w[0] for w in items[i:j])
        if key in reviewed or any(
            e.action in ("Mute", "Skip") and e.start <= start and e.end >= end for e in edits
        ):
            continue
        a, b = padded(start, end, settings, duration,
                      items[i-1][2] if i else None,
                      items[j][1] if j < len(items) else None)
        if a < b:
            result.append(Suggestion(key, a, b, phrase, f"{before} [{actual}] {after}".strip()))
    return result


def load_model(device, name=MODEL):
    print(f"Loading {name}...", flush=True)
    from faster_whisper import WhisperModel
    if not models.installed(name):
        print(f"Downloading {name}...", flush=True)
        models.download(name)
    options = dict(device=device, compute_type="int8" if device == "cpu" else "float16",
                   download_root=str(models.ROOT))
    return WhisperModel(name, local_files_only=True, **options)


def recognize(model, source):
    segments, _ = model.transcribe(str(source), language="en", word_timestamps=True,
                                   vad_filter=True, condition_on_previous_text=False)
    return segments


def transcribe(source, duration, device, name=MODEL):
    import av

    identity = fingerprint(source, name)
    model = load_model(device, name)
    print("Reading the first audio track...", flush=True)
    with av.open(str(source)) as media:
        audio = media.streams.audio[0]
        offset = round(1000 * ((audio.start_time or 0) * audio.time_base -
                               (media.start_time or 0) / av.time_base))
    segments = recognize(model, source)
    words = []
    print(f"Scanning dialogue on {device.upper()}...", flush=True)
    for segment in segments:
        for word in segment.words or []:
            a = max(0, offset + round(1000 * word.start))
            b = max(a, offset + round(1000 * word.end))
            words.append([word.word.strip(), a, b])
        print(f"progress={min(99, int(segment.end * 100000 / duration))}", flush=True)
    if identity != fingerprint(source, name):
        raise ValueError("Movie changed during transcription. Please scan again.")
    atomic_json(transcript_file(source, name), dict(source=identity, words=words, revision=models.revision(name)))


def run(source, duration, auto, name=MODEL):
    if auto:
        import ctranslate2
        if ctranslate2.get_cuda_device_count():
            try:
                transcribe(source, duration, "cuda", name)
                return
            except (ValueError, RuntimeError, OSError, MemoryError):
                print("GPU unavailable, retrying on CPU...", flush=True)
    transcribe(source, duration, "cpu", name)


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:4] != ["cpu"], sys.argv[4] if len(sys.argv) > 4 else MODEL)
