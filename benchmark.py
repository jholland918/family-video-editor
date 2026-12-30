"""Repeatable, local speech benchmarks. The runner never reads or writes editor decisions."""
import argparse
import json
import platform
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from editor import EDIT_CATEGORIES, LEGACY_CATEGORIES, Project, atomic_json
import speech
import speech_models as models

REJECTION_REASONS = ("False alarm", "Intentional exception")
KINDS = ("Confirmed", "Missed", "Timing correction", *REJECTION_REASONS)
CATEGORIES = EDIT_CATEGORIES


def event(start, end, phrase, kind="Confirmed", category="Language", context=""):
    return dict(id=uuid4().hex, start=start, end=end, phrase=phrase.strip(), kind=kind,
                category=category, context=context.strip())


def union(ranges):
    result = []
    for a, b in sorted(ranges):
        if result and a <= result[-1][1]:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def length(ranges):
    return sum(b-a for a, b in union(ranges))


def source_id(project):
    stat = project.source.stat()
    return [project.source.name, project.duration, stat.st_size, stat.st_mtime_ns]


def reference_path(project):
    return project.source.with_suffix(".reference.json")


def results_dir(project):
    return project.source.with_suffix(".benchmarks")


def active_words():
    try:
        data = json.loads(speech.SETTINGS.read_text(encoding="utf8"))
        if "profiles" in data:
            data = data["profiles"][data["active"]]
        return list(data["words"])
    except (OSError, ValueError, KeyError, TypeError):
        return list(speech.DEFAULTS["words"])


def new_reference(project):
    return dict(version=1, source=source_id(project), ranges=[], events=[],
                words=active_words(), imported=[], revision=uuid4().hex)


def validate(project, ref):
    if ref["version"] != 1 or ref["source"] != source_id(project):
        raise ValueError("The reference belongs to a different movie or file version.")
    if not ref["words"] or not all(speech.tokens(w) for w in ref["words"]):
        raise ValueError("Enter a benchmark word list, one word or phrase per line.")
    for a, b in ref["ranges"]:
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= project.duration:
            raise ValueError("Choose a valid reviewed interval inside the movie.")
    seen = set()
    for item in ref["events"]:
        event_key = (item["category"], item["start"], item["end"], tuple(speech.tokens(item["phrase"])))
        if event_key in seen:
            raise ValueError("Duplicate event. Keep one decision per word at the same time.")
        seen.add(event_key)
        a, b = item["start"], item["end"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= project.duration:
            raise ValueError("Invalid reference event timing.")
        category = LEGACY_CATEGORIES.get(item["category"], item["category"])
        if item["kind"] not in KINDS or category not in CATEGORIES:
            raise ValueError("Unknown reference category or decision.")
        if item["category"] == "Language" and not speech.tokens(item["phrase"]):
            raise ValueError("Enter the word or phrase for each language event.")
        if item["category"] == "Language" and any(
            a < y and x < b and not (x <= a and b <= y) for x, y in union(ref["ranges"])
        ):
            raise ValueError("A reviewed interval cuts through a language event. Extend its boundaries.")


def read_reference(project):
    ref = json.loads(reference_path(project).read_text(encoding="utf8"))
    validate(project, ref)
    return ref


def save_reference(project, ref):
    validate(project, ref)
    data = dict(ref, ranges=union(ref["ranges"]))
    if reference_path(project).exists() and data == read_reference(project):
        return data
    data["revision"] = uuid4().hex
    atomic_json(reference_path(project), data)
    return data


def pair_events(expected, found, aliases=None):
    """Ordered one-to-one matches per normalized phrase, using unpadded times."""
    pairs = {}
    def phrase(item):
        parts = tuple(speech.tokens(item["phrase"]))
        return (aliases or {}).get(parts, parts)
    for key in {phrase(e) for e in expected}:
        left = [i for i, e in enumerate(expected) if phrase(e) == key]
        right = [j for j, e in enumerate(found) if phrase(e) == key]
        # Maximize matched occurrences, then minimize total boundary error.
        previous = [(0, 0)] * (len(right)+1)
        directions = []
        for i in left:
            current = [(0, 0)]
            path = bytearray()
            for col, j in enumerate(right):
                a, b = expected[i], found[j]
                choices = [previous[col+1], current[col]]
                if max(a["start"], b["start"]) <= min(a["end"], b["end"]) + 250:
                    count, error = previous[col]
                    distance = abs(a["start"]-b["start"]) + abs(a["end"]-b["end"])
                    choices.append((count+1, error-distance))
                best = max(choices)
                current.append(best)
                path.append(choices.index(best))
            directions.append(path)
            previous = current
        i, j = len(left), len(right)
        while i and j:
            direction = directions[i-1][j-1]
            if direction == 2:
                pairs[left[i-1]] = right[j-1]
            i -= direction != 1
            j -= direction != 0
    return pairs


def evaluate(ref, words, padding, timing="fixed"):
    if not 0 <= padding <= 2000:
        raise ValueError("Padding must be between 0 and 2000 ms.")
    ranges = union(ref["ranges"])
    duration = ref["source"][1]
    verified = length(ranges)
    if not verified:
        raise ValueError("Mark at least one thoroughly reviewed interval before benchmarking.")
    rows, truth = [], []
    aliases = speech.families(ref["words"])
    hits = misses = false = exceptions = 0
    for start, end in ranges:
        expected = sorted((e for e in ref["events"] if e["category"] == "Language"
                           and start <= e["start"] < e["end"] <= end), key=lambda e: e["start"])
        raw = [w for w in words if start <= w[1] < end]
        found = [asdict(m) for m in speech.match(raw, dict(words=ref["words"], padding=0),
                                                 end, [], set())]
        pairs = pair_events(expected, found, aliases)
        used = set(pairs.values())
        settings = dict(words=ref["words"], padding=padding, timing=timing)
        found = [asdict(m) for m in speech.match(raw, settings, end, [], set())]
        for m in found:
            m["start"] = max(start, m["start"])
        for i, target in enumerate(expected):
            prediction = found[pairs[i]] if i in pairs else None
            if target["kind"] in ("False alarm", "Intentional exception"):
                if prediction is None:
                    continue
                if target["kind"] == "Intentional exception":
                    exceptions += 1
                    rows.append(dict(status="Exception", expected=target, found=prediction))
                    continue
                false += 1
                rows.append(dict(status="False alarm", expected=target, found=prediction))
            else:
                truth.append((target["start"], target["end"]))
                row = dict(expected=target, found=prediction)
                if prediction:
                    hits += 1
                    row["start_error"] = prediction["start"] - target["start"]
                    row["end_error"] = prediction["end"] - target["end"]
                    row["status"] = "Timing" if row["start_error"] or row["end_error"] else "Exact"
                else:
                    misses += 1
                    row["status"] = "Missed"
                rows.append(row)
        for j, prediction in enumerate(found):
            if j not in used:
                false += 1
                rows.append(dict(status="False alarm", expected=None, found=prediction))
    rows.sort(key=lambda r: (r["expected"] or r["found"])["start"])
    muted = [(r["found"]["start"], r["found"]["end"]) for r in rows
             if r["found"] and r["status"] != "Exception"]
    combined = length(truth + muted)
    stats = dict(verified_ms=verified, full_movie=verified == duration, hits=hits, misses=misses,
                 false_alarms=false, exceptions=exceptions, false_per_hour=false * 3600000 / verified,
                 recall=hits/(hits+misses) if hits+misses else None,
                 precision=hits/(hits+false) if hits+false else None,
                 uncovered_ms=combined-length(muted), excess_ms=combined-length(truth))
    for edge in ("start", "end"):
        values = [abs(r[edge+"_error"]) for r in rows if "start_error" in r]
        stats[edge+"_mae_ms"] = sum(values)/len(values) if values else None
    return stats, rows

def scan(project, ranges, name):
    if not project.audio:
        raise ValueError("Speech benchmarking requires an audio track.")
    model = speech.load_model("cpu", name)
    words = []
    with TemporaryDirectory() as tmp:
        clip = Path(tmp) / "excerpt.wav"
        for index, (a, b) in enumerate(ranges, 1):
            print(f"Scanning verified excerpt {index} of {len(ranges)}", flush=True)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(a/1000),
                            "-i", str(project.source), "-t", str((b-a)/1000), "-map", "0:a:0",
                            "-ar", "16000", "-ac", "1", "-af", "aresample=async=1:first_pts=0",
                            str(clip)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for segment in speech.recognize(model, clip):
                for word in segment.words or []:
                    x = a + max(0, round(word.start*1000))
                    y = a + max(0, round(word.end*1000))
                    if x < b:
                        words.append([word.word.strip(), x, min(b, max(x+1, y))])
    return words


def run(project, paddings, names=(speech.MODEL,), timings=("fixed",), cases=None):
    ref = read_reference(project)
    ranges = union(ref["ranges"])
    if not ranges:
        raise ValueError("Mark at least one verified interval.")
    if not cases:
        cases = [(n, p, t) for n in names for p in paddings for t in timings]
    jobs = {}
    for name, padding, timing in cases:
        if name not in models.REPOS or not 0 <= padding <= 2000 or timing not in speech.TIMINGS:
            raise ValueError("Choose a supported model, padding from 0 to 2000 ms and a supported timing strategy.")
        jobs.setdefault(name, []).append((padding, timing))
    batch = uuid4().hex
    for name, strategies in jobs.items():
        run_model(project, ref, ranges, batch, name, strategies)


def run_model(project, ref, ranges, batch, name, strategies):
    start = time.perf_counter()
    words = scan(project, ranges, name)
    elapsed = time.perf_counter() - start
    if ref["source"] != source_id(project):
        raise ValueError("Movie changed during the benchmark.")
    folder = results_dir(project)
    folder.mkdir(exist_ok=True)
    revision = models.revision(name)
    for padding, timing in dict.fromkeys(strategies):
        start = time.perf_counter()
        stats, rows = evaluate(ref, words, padding, timing)
        run = dict(version=1, batch=batch, created=datetime.now(timezone.utc).isoformat(),
                   model=name, model_revision=revision, device="cpu", compute_type="int8",
                   hardware=platform.processor() or platform.machine(), platform=platform.platform(),
                   packages={p: version(p) for p in ("faster-whisper", "ctranslate2", "av")},
                   settings=dict(padding=padding, timing=timing, language="en", vad=True, track=0,
                                 condition_on_previous_text=False, match_tolerance_ms=250),
                   reference=ref, scan_seconds=elapsed, scoring_seconds=time.perf_counter()-start,
                   review_seconds=0, observations={}, stats=stats, rows=rows)
        path = folder / f"{batch}-{name}-{padding}-{timing}.json"
        atomic_json(path, run)
        scope = "whole movie" if stats["full_movie"] else "excerpt"
        print(f"{name} {timing} / {scope} {stats['verified_ms']/1000:g}s, {padding} ms padding, "
              f"{stats['misses']} missed, {stats['false_alarms']} false alarms, "
              f"{stats['uncovered_ms']} ms uncovered, {stats['excess_ms']} ms excess", flush=True)
        print(path, flush=True)
        for row in rows:
            if row["status"] == "Exact":
                continue
            target = row["expected"] or row["found"]
            details = (f" start {row['start_error']:+d} ms, end {row['end_error']:+d} ms"
                       if "start_error" in row else "")
            print(f"  {target['start']/1000:.3f}s {row['status']} {target['phrase']}{details}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path, help="Original MP4 or MKV with a saved .reference.json")
    parser.add_argument("--padding", nargs="+", type=int, default=[0, 100], metavar="MS")
    parser.add_argument("--models", nargs="+", choices=list(models.REPOS), default=[speech.MODEL])
    parser.add_argument("--timing", nargs="+", choices=list(speech.TIMINGS), default=["fixed"])
    parser.add_argument("--case", action="append", nargs=3, metavar=("MODEL", "MS", "TIMING"),
                        help="Run only the specified cases, one --case per comparison column.")
    args = parser.parse_args()
    try:
        cases = [(name, int(ms), mode) for name, ms, mode in args.case or []]
        run(Project.open(args.movie.resolve(), load_edits=False), args.padding, args.models,
            args.timing, cases)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Benchmark failed: {exc}\n")
