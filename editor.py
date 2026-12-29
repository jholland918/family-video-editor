import json
import os
import subprocess
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from tempfile import NamedTemporaryFile


EDIT_CATEGORIES = (
    "Language", "Violence", "Blood & Gore", "Nudity", "Sexual Content",
    "Suggestive Content", "Bullying", "Drugs & Alcohol", "Smoking",
    "Frightening Content", "Crude Humor", "Offensive Gestures", "Sensitive Themes", "Other",
)
LEGACY_CATEGORIES = {"Gesture": "Offensive Gestures", "Other visual": "Other"}
VISUAL_ACTIONS = ("Blackout", "Skip", "Blur", "Pixelate")


@dataclass(frozen=True, order=True)
class Edit:
    start: int
    end: int
    action: str
    phrase: str = field(default="", compare=False)
    feedback_id: str = field(default="", compare=False)
    category: str = field(default="", compare=False)
    label: str = field(default="", compare=False)
    notes: str = field(default="", compare=False)

    def validate(self, duration, audio):
        if (type(self.start) is not int or type(self.end) is not int
                or not 0 <= self.start < self.end <= duration):
            raise ValueError("Choose an end time after the start, within the video.")
        if self.action not in ("Mute", *VISUAL_ACTIONS):
            raise ValueError("Unknown edit type.")
        if not audio and self.action == "Mute":
            raise ValueError("This video has no audio track.")


def atomic_json(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        name.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


@dataclass(frozen=True)
class Suggestion:
    key: str
    start: int
    end: int
    phrase: str
    context: str
    action: str = "Mute"
    timing_adjusted: bool = False
    original_times: tuple[int, int] | None = None

    def with_timing(self, start, end):
        if self.timing_adjusted and self.original_times is None:
            return replace(self, start=start, end=end)
        original = self.original_times or (self.start, self.end)
        return replace(self, start=start, end=end, original_times=original,
                       timing_adjusted=(start, end) != original)

    def timing_changed(self, times):
        if self.original_times is not None:
            return times != self.original_times
        # Older saved suggestions only recorded whether timing was adjusted.
        return self.timing_adjusted or times != (self.start, self.end)

    @property
    def visual(self):
        return self.action in VISUAL_ACTIONS


@dataclass
class Project:
    source: Path
    duration: int
    audio: bool
    edits: list[Edit]
    pending: list[Suggestion] = field(default_factory=list)
    reviewed: set[str] = field(default_factory=set)

    subtitles: tuple = ()
    notes: list[dict] = field(default_factory=list)

    @property
    def file(self):
        return self.source.with_suffix(".family.json")

    @classmethod
    def open(cls, source, *, load_edits=True):
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", source],
            capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace") or "Cannot read this video.")
        info = json.loads(result.stdout)
        streams = info["streams"]
        if not any(s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
                   for s in streams):
            raise ValueError("No video track found.")
        duration = round(float(info["format"].get("duration", 0)) * 1000)
        if not 0 < duration < 86400000:
            raise ValueError("Expected a video under 24 hours with a known duration.")
        project = cls(source, duration, any(s["codec_type"] == "audio" for s in streams), [])
        project.subtitles = tuple(
            (s["index"], s.get("tags", {}).get("language", "unknown"))
            for s in streams if s.get("codec_name") in {"mov_text", "subrip", "ass", "ssa", "webvtt", "text"})
        if load_edits and project.file.exists():
            data = json.loads(project.file.read_text(encoding="utf8"))
            if data["version"] != 1 or data["source"] != source.name or data["duration"] != duration:
                raise ValueError(f"Project does not match this video. Check {project.file.name}.")
            project.notes = data.get("notes", [])
            for item in data["edits"]:
                edit = Edit(**item)
                edit.validate(duration, project.audio)
                project.edits.append(edit)
            if any("feedback_id" not in item or "phrase" not in item for item in data["edits"]):
                project.recover_feedback(data["edits"])
            for i, edit in enumerate(project.edits):
                if not edit.category:
                    note = project.feedback_for(edit)
                    category = note["category"] if note else (
                        "Language" if edit.phrase or edit.action == "Mute" else "Other")
                    label = edit.label
                    if (note and note["kind"] == "Missed" and category != "Language"
                            and note["phrase"] != category):
                        label = note["phrase"]
                    project.edits[i] = replace(edit, label=label,
                                               category=LEGACY_CATEGORIES.get(category, category))
            project.reviewed = set(data.get("reviewed", []))
            for item in data.get("pending", []):
                if item.get("original_times") is not None:
                    item["original_times"] = tuple(item["original_times"])
                suggestion = Suggestion(**item)
                Edit(suggestion.start, suggestion.end, suggestion.action).validate(duration, project.audio)
                project.pending.append(suggestion)
        return project

    def recover_feedback(self, saved_edits):
        """Link older project examples only when the match is unambiguous."""
        matches = [[] for edit in self.edits]
        for note in self.notes:
            if note.get("kind") not in ("Confirmed", "Timing correction", "Missed"):
                continue
            language = note["category"] == "Language"
            actions = ("Mute", "Skip") if language else VISUAL_ACTIONS
            a, b = note["start"], note["end"]
            # Confirmed speech examples can exclude the automatic mute padding.
            padded = language and note["kind"] == "Confirmed"
            candidates = [i for i, edit in enumerate(self.edits)
                          if edit.action in actions and edit.start <= a < b <= edit.end
                          and (padded or (edit.start, edit.end) == (a, b))]
            if len(candidates) == 1:
                matches[candidates[0]].append(note)
        for i, notes in enumerate(matches):
            if len(notes) != 1:
                continue
            note = notes[0]
            edit = self.edits[i]
            phrase = note["phrase"] if note["category"] == "Language" else ""
            self.edits[i] = replace(edit, phrase=saved_edits[i].get("phrase", phrase),
                                    feedback_id=saved_edits[i].get("feedback_id", note["id"]))

    def feedback_for(self, edit):
        if edit and edit.feedback_id:
            return next((n for n in self.notes if n["id"] == edit.feedback_id), None)

    def save(self, edits, pending=None, reviewed=None, notes=None):
        notes = self.notes if notes is None else notes
        pending = self.pending if pending is None else pending
        reviewed = self.reviewed if reviewed is None else reviewed
        for edit in edits:
            edit.validate(self.duration, self.audio)
        edits = sorted(edits)
        if skips(edits, 0, self.duration) == [(0, self.duration)]:
            raise ValueError("Leave at least part of the movie outside the skipped ranges.")
        data = dict(version=1, source=self.source.name, duration=self.duration,
                    edits=[asdict(e) for e in edits], reviewed=sorted(reviewed), notes=notes,
                    pending=[asdict(item) for item in pending])
        atomic_json(self.file, data)
        self.pending, self.reviewed, self.notes = pending, reviewed, notes
        self.edits = edits


def skips(edits, start, end):
    ranges = []
    for edit in sorted(edits):
        a, b = max(start, edit.start), min(end, edit.end)
        if edit.action != "Skip" or a >= b:
            continue
        if ranges and a <= ranges[-1][1]:
            a, b = ranges[-1][0], max(b, ranges[-1][1])
            ranges.pop()
        ranges.append((a, b))
    return ranges


def render_args(project, target, preview=None):
    """Preview times are relative to an accurately sought input."""
    start, end = preview or (0, project.duration)
    args = ["-nostdin", "-v", "error", "-progress", "pipe:1", "-n"]
    if preview:
        args += ["-ss", str(start / 1000)]
    args += ["-i", str(project.source), "-map", "0:V:0", "-map", "0:a:0?",
             "-map_metadata", "-1", "-map_chapters", "-1"]
    cuts = skips(project.edits, start, end)
    remaining = end - start - sum(b - a for a, b in cuts)
    if remaining <= 0:
        raise ValueError("This range is entirely skipped. Preview the surrounding scene instead.")
    args += ["-t", str(remaining / 1000)]

    def condition(action):
        return "+".join(
            f"gte(t,{max(0, e.start-start)/1000})*lt(t,{(e.end-start)/1000})"
            for e in project.edits if e.action == action and e.end > start and e.start < end)

    black = condition("Blackout")
    mute = condition("Mute")
    video = [f"drawbox=color=black:t=fill:enable='{black}'"] if black else []
    for action, effect in (("Blur", "gblur=sigma=40:steps=2"),
                           ("Pixelate", "pixelize=w=48:h=48")):
        when = condition(action)
        if when:
            video.append(f"{effect}:enable='{when}'")
    audio = [f"volume=0:enable='{mute}'"] if mute else []
    if cuts:
        # Evaluate every edit in source time. Close gaps only after applying filters.
        drop = condition("Skip")
        shift = "+".join(f"gte(T,{(b-start)/1000})*{(b-a)/1000}" for a, b in cuts)
        video += [f"select='not({drop})'", f"setpts='PTS-({shift})/TB'"]
        audio += ["asetnsamples=n=128:p=0", f"aselect='not({drop})'",
                  f"asetpts='PTS-({shift})/TB'"]
        args += ["-fps_mode", "vfr"]
    if video:
        args += ["-vf", ",".join(video)]
    if video or preview:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    else:
        args += ["-c:v", "copy"]
    if audio and project.audio:
        args += ["-af", ",".join(audio)]
    if audio or preview:
        args += ["-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-c:a", "copy"]
    return args + [str(target)]
