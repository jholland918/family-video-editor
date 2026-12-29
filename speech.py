"""Local English transcription worker and dictionary matching. No Qt dependency."""
import json
import re
import sys
from pathlib import Path

from editor import Suggestion, atomic_json

ROOT = Path(__file__).resolve().parent
MODEL = "small.en"
SETTINGS = ROOT / "filters.local.json"
DEFAULTS = {
    "words": ["ass", "asshole", "assholes", "bastard", "bitch", "bitches", "bullshit",
              "crap", "damn", "dammit", "dick", "fuck", "fucked", "fucker", "fucking",
              "goddamn", "god damn", "hell", "motherfucker", "piss", "shit", "shitty",
              "son of a bitch"],
    "padding": 100,
}


def fingerprint(source):
    stat = source.stat()
    return [MODEL, source.name, stat.st_size, stat.st_mtime_ns, 1]


def cached_words(source):
    try:
        data = json.loads(source.with_suffix(".transcript.json").read_text(encoding="utf8"))
        if data["source"] == fingerprint(source):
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


def match(words, settings, duration, edits, reviewed):
    """Prefer the longest adjacent phrase, matching complete tokens only."""
    phrases = {}
    for entry in settings["words"]:
        parts = tokens(entry)
        if parts:
            phrases.setdefault(parts[0], []).append(parts)
    items = [(token, a, b) for word, a, b in words for token in tokens(word)]
    result = []
    pad = settings["padding"]
    i = 0
    while i < len(items):
        first, start, _ = items[i]
        length = 0
        for parts in phrases.get(first, []):
            group = items[i:i+len(parts)]
            if (len(parts) > length and [w[0] for w in group] == parts
                    and all(y[1] - x[2] <= 800 for x, y in zip(group, group[1:]))):
                length = len(parts)
        if not length:
            i += 1
            continue
        j = i + length
        end = items[j-1][2]
        phrase = " ".join(w[0] for w in items[i:j])
        key = f"{start}-{end}:{phrase}"
        before = " ".join(w[0] for w in items[max(0, i-5):i])
        after = " ".join(w[0] for w in items[j:j+5])
        i = j
        if key in reviewed or any(
            e.action in ("Mute", "Skip") and e.start <= start and e.end >= end for e in edits
        ):
            continue
        a, b = max(0, start-pad), min(duration, max(start+1, end)+pad)
        if a < b:
            result.append(Suggestion(key, a, b, phrase, f"{before} [{phrase}] {after}".strip()))
    return result


def load_model(device):
    print("Loading local speech model...", flush=True)
    from faster_whisper import WhisperModel
    options = dict(device=device, compute_type="int8" if device == "cpu" else "float16", download_root=str(ROOT / ".models"))
    try:
        model = WhisperModel(MODEL, local_files_only=True, **options)
    except (OSError, ValueError, RuntimeError):
        print("Downloading English speech model (first scan only)...", flush=True)
        model = WhisperModel(MODEL, **options)
    return model


def recognize(model, source):
    segments, _ = model.transcribe(str(source), language="en", word_timestamps=True,
                                   vad_filter=True, condition_on_previous_text=False)
    return segments


def transcribe(source, duration, device):
    import av

    identity = fingerprint(source)
    model = load_model(device)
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
    if identity != fingerprint(source):
        raise ValueError("Movie changed during transcription. Please scan again.")
    atomic_json(source.with_suffix(".transcript.json"), dict(source=identity, words=words))


def run(source, duration, auto):
    if auto:
        import ctranslate2
        if ctranslate2.get_cuda_device_count():
            try:
                transcribe(source, duration, "cuda")
                return
            except (ValueError, RuntimeError, OSError, MemoryError):
                print("GPU unavailable, retrying on CPU...", flush=True)
    transcribe(source, duration, "cpu")


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), "cpu" not in sys.argv[3:])
