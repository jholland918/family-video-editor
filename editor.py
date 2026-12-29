import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True, order=True)
class Edit:
    start: int
    end: int
    action: str

    def validate(self, duration, audio):
        if (type(self.start) is not int or type(self.end) is not int
                or not 0 <= self.start < self.end <= duration):
            raise ValueError("Choose an end time after the start, within the video.")
        if self.action not in ("Mute", "Blackout"):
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


@dataclass
class Project:
    source: Path
    duration: int
    audio: bool
    edits: list[Edit]
    pending: list[Suggestion] = field(default_factory=list)
    reviewed: set[str] = field(default_factory=set)

    @property
    def file(self):
        return self.source.with_suffix(".family.json")

    @classmethod
    def open(cls, source):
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
        if project.file.exists():
            data = json.loads(project.file.read_text(encoding="utf8"))
            if data["version"] != 1 or data["source"] != source.name or data["duration"] != duration:
                raise ValueError(f"Project does not match this video. Check {project.file.name}.")
            for item in data["edits"]:
                edit = Edit(**item)
                edit.validate(duration, project.audio)
                project.edits.append(edit)
            project.reviewed = set(data.get("reviewed", []))
            for item in data.get("pending", []):
                suggestion = Suggestion(**item)
                Edit(suggestion.start, suggestion.end, "Mute").validate(duration, project.audio)
                project.pending.append(suggestion)
        return project

    def save(self, edits, pending=None, reviewed=None):
        pending = self.pending if pending is None else pending
        reviewed = self.reviewed if reviewed is None else reviewed
        for edit in edits:
            edit.validate(self.duration, self.audio)
        edits = sorted(edits)
        data = dict(version=1, source=self.source.name, duration=self.duration,
                    edits=[asdict(e) for e in edits], reviewed=sorted(reviewed),
                    pending=[asdict(item) for item in pending])
        atomic_json(self.file, data)
        self.pending, self.reviewed = pending, reviewed
        self.edits = edits


def render_args(project, target, preview=None):
    """Preview times are relative to an accurately sought input."""
    start, end = preview or (0, project.duration)
    args = ["-nostdin", "-v", "error", "-progress", "pipe:1", "-n"]
    if preview:
        args += ["-ss", str(start / 1000)]
    args += ["-i", str(project.source), "-map", "0:V:0", "-map", "0:a:0?",
             "-map_metadata", "-1", "-map_chapters", "-1"]
    args += ["-t", str((end - start) / 1000)]

    def condition(action):
        return "+".join(
            f"gte(t,{max(0, e.start-start)/1000})*lt(t,{(e.end-start)/1000})"
            for e in project.edits if e.action == action and e.end > start and e.start < end)

    black = condition("Blackout")
    mute = condition("Mute")
    if black:
        args += ["-vf", f"drawbox=color=black:t=fill:enable='{black}'"]
    if black or preview:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    else:
        args += ["-c:v", "copy"]
    if mute:
        args += ["-af", f"volume=0:enable='{mute}'"]
    if mute or preview:
        args += ["-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-c:a", "copy"]
    return args + [str(target)]

