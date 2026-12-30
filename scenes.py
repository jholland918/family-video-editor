"""Local scene checklist, independent of edits and automatic scans."""
from dataclasses import asdict, dataclass
import json
import re

from editor import atomic_json

STATES = ("Still looking", "Found", "Dismissed")
BULLET = re.compile(r"^\s*(?:[-*+•–]|\d+[.)])\s+")
CLOCK = r"\d{1,3}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
TO = r"\s*(?:[-–—]|to|through)\s*~?\s*"
TIME = re.compile(
    rf"(?<![\d:])(?:(?P<start>{CLOCK})(?:{TO}(?P<end>{CLOCK}))?"
    rf"|(?P<minute>\d{{1,3}})(?:{TO}(?P<last>\d{{1,3}}))?\s*min(?:ute)?s?\b)(?![\d:])",
    re.I,
)


@dataclass
class Scene:
    label: str
    start: int | None = None
    end: int | None = None
    original: str = ""
    status: str = "Still looking"

    def window(self, duration):
        if self.start is None:
            return None
        if self.end is not None:
            return self.start, self.end
        return max(0, self.start - 60000), min(duration, self.start + 60000)

    def validate(self, duration):
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("Enter a scene description.")
        if not isinstance(self.original, str) or self.status not in STATES:
            raise ValueError("Invalid checklist entry.")
        for t in (self.start, self.end):
            if t is not None and (type(t) is not int or not 0 <= t <= duration):
                raise ValueError("Time outside the movie. Correct it or clear the field.")
        if self.start == duration:
            raise ValueError("The scene must start before the movie ends.")
        if self.end is not None and (self.start is None or self.end <= self.start):
            raise ValueError("A range needs a start and a later end.")


def stamp(ms):
    if ms is None:
        return ""
    seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}" + (f".{fraction:03}" if fraction else "")


def parse_clock(value):
    value = value.strip().replace(",", ".")
    if not value:
        return None
    if not re.fullmatch(CLOCK, value):
        raise ValueError("Enter MM:SS or H:MM:SS, or leave the time blank.")
    clock, _, fraction = value.partition(".")
    parts = [int(n) for n in clock.split(":")]
    if any(n >= 60 for n in parts[1:]):
        raise ValueError("Minutes and seconds after a colon must be below 60.")
    seconds = 0
    for n in parts:
        seconds = seconds * 60 + n
    return seconds * 1000 + int(fraction.ljust(3, "0"))


def parse_list(text):
    """Keep source text available for checking suggested labels and times."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    bullets = [BULLET.sub("", line) for line in lines if BULLET.match(line)]
    entries = []
    previous = 0
    for raw in bullets or lines:
        line = raw.replace("**", "").replace("\x60", "").replace("&#x20;", "").strip()
        if not line:
            continue
        match = TIME.search(line)
        start = end = None
        label = line
        if match:
            if match["minute"]:
                start = int(match["minute"]) * 60000
                if match["last"]:
                    end = int(match["last"]) * 60000
            else:
                try:
                    start = parse_clock(match["start"])
                    end = parse_clock(match["end"] or "")
                except ValueError:
                    entries.append(Scene(line, original=raw))
                    continue
                # In a chronological list, 1:02–1:07 after 56–60 minutes
                # usually means hours and minutes. Never reinterpret H:MM:SS.
                if (end is not None and previous >= 45*60000 and start < 5*60000
                        and all(re.fullmatch(r"[1-4]:\d{2}", match[k]) for k in ("start", "end"))
                        and start*60 >= previous):
                    start, end = start*60, end*60
            previous = start
            before = line[:match.start()].rstrip(" \t~≈:–—-([|*")
            before = re.sub(r"\b(?:at|around|about|roughly|approximately|approx\.?)$", "",
                            before, flags=re.I).rstrip(" :–—-,")
            after = line[match.end():].lstrip(" \t.:–—-)]|*,")
            heading = re.match(r"\*\*(.+?)\*\*", raw)
            if heading and not TIME.search(heading[1]):
                before = heading[1].rstrip(" :")
            label = before or after or "Scene"
        entries.append(Scene(label, start, end, raw))
    return entries


def load(project):
    path = project.source.with_suffix(".scenes.json")
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf8"))
    if (data["version"] not in (1, 2) or data["source"] != project.source.name
            or data["duration"] != project.duration or not isinstance(data["scenes"], list)):
        raise ValueError("This checklist does not match the movie.")
    if data["version"] == 1:
        for item in data["scenes"]:
            if not isinstance(item, dict) or type(item.get("checked", False)) is not bool:
                raise ValueError("Invalid checklist entry.")
            item["status"] = "Found" if item.pop("checked", False) else "Still looking"
    entries = [Scene(**entry) for entry in data["scenes"]]
    for entry in entries:
        entry.validate(project.duration)
    return entries


def save(project, entries):
    for entry in entries:
        entry.validate(project.duration)
    atomic_json(project.source.with_suffix(".scenes.json"), dict(
        version=2, source=project.source.name, duration=project.duration,
        scenes=[asdict(entry) for entry in entries]))
