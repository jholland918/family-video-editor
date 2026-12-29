"""Local visual scan worker. Only timestamps, category names and scores leave memory."""
import json
import math
import sys
from pathlib import Path

from editor import Suggestion, atomic_json

CATEGORIES = {
    "FEMALE_BREAST_EXPOSED": "Exposed breasts",
    "BUTTOCKS_EXPOSED": "Exposed buttocks",
    "FEMALE_GENITALIA_EXPOSED": "Exposed genitals",
    "MALE_GENITALIA_EXPOSED": "Exposed genitals",
    "ANUS_EXPOSED": "Exposed anus",
}
DEFAULTS = dict(fps=2, threshold=60, padding=500, action="Blackout", reset=False)


def identity(source, fps):
    stat = source.stat()
    return ["nudenet-320-v1", source.name, stat.st_size, stat.st_mtime_ns, fps]


def cache_file(source, fps):
    return source.with_suffix(f".{fps}fps.visual.json")


def cached_hits(source, fps):
    # Before model-specific caches, any one sample rate could occupy this file.
    paths = [source.with_suffix(".visual.json"), cache_file(source, fps)]
    for path in sorted((p for p in paths if p.exists()), key=lambda p: p.stat().st_mtime_ns, reverse=True):
        hits = read_hits(path, source, fps)
        if hits is not None:
            return hits
    return None


def read_hits(path, source, fps):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if data["source"] != identity(source, fps):
            return None
        hits = data["hits"]
        if isinstance(hits, list) and all(
            type(t) is int and t >= 0 and label in CATEGORIES and 0 <= score <= 1
            for t, label, score in hits
        ):
            return hits
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        pass
    return None


def suggestions(hits, settings, project, reviewed):
    """Join nearby samples, allowing a single missed sample between hits."""
    step = 1000 // settings["fps"]
    margin = step // 2 + settings["padding"]
    groups = []
    for ms, label, score in sorted(hits):
        if score * 100 < settings["threshold"] or ms >= project.duration:
            continue
        if not groups or ms - groups[-1][-1][0] > max(2 * margin, 2 * step + 50):
            groups.append([])
        groups[-1].append((ms, label, score))
    result = []
    for group in groups:
        first, last = group[0][0], group[-1][0]
        key = f"visual:{first}-{last}"
        a, b = max(0, first-margin), min(project.duration, last+margin)
        if key in reviewed or any(e.action != "Mute" and e.start <= a and e.end >= b
                                  for e in project.edits):
            continue
        labels = ", ".join(sorted({CATEGORIES[label] for _, label, _ in group}))
        score = max(hit[2] for hit in group)
        context = f"{labels} / peak score {score:.0%}. Check both boundaries."
        result.append(Suggestion(key, a, b, f"Visual {score:.0%}", context, settings["action"]))
    return result


def scan(source, duration, fps, detector=None):
    import av
    import numpy as np

    fingerprint = identity(source, fps)
    if detector is None:
        from nudenet import NudeDetector
        detector = NudeDetector()
    hits = []
    samples = 0
    next_ms = 0
    progress = -1
    print("Scanning video locally...", flush=True)
    with av.open(str(source)) as media:
        video = next(s for s in media.streams.video if not s.disposition.value & 0x400)
        video.thread_type = "AUTO"
        origin = (media.start_time or 0) / av.time_base
        for frame in media.decode(video):
            if frame.pts is None:
                continue
            ms = max(0, round((frame.time - origin) * 1000))
            if ms < next_ms:
                continue
            next_ms = (ms * fps // 1000 + 1) * 1000 // fps
            scale = min(1, 640 / max(frame.width, frame.height))
            pixels = frame.to_ndarray(width=round(frame.width * scale),
                                      height=round(frame.height * scale), format="bgr24")
            if frame.rotation:
                pixels = np.ascontiguousarray(np.rot90(pixels, frame.rotation // 90))
            samples += 1
            for hit in detector.detect(pixels):
                if hit["class"] in CATEGORIES and math.isfinite(hit["score"]):
                    hits.append([ms, hit["class"], float(hit["score"])])
            percent = min(99, ms * 100 // duration)
            if percent != progress:
                print(f"progress={percent}", flush=True)
                progress = percent
    if not samples:
        raise ValueError("No timestamped video frames could be decoded.")
    if fingerprint != identity(source, fps):
        raise ValueError("Movie changed during the scan. Please scan again.")
    atomic_json(cache_file(source, fps), dict(source=fingerprint, hits=hits))


if __name__ == "__main__":
    scan(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
