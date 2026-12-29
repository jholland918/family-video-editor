"""Subtitle cues supply context and additional suggestions, never word-level timing."""
import html
import re
from dataclasses import replace

import speech

TIME = r"(\d+):(\d{2}):(\d{2})[,.](\d{3})"
TIMING = re.compile(TIME + r"\s*-->\s*" + TIME)


def milliseconds(parts):
    h, m, s, ms = map(int, parts)
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def parse(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "").strip()):
        lines = block.splitlines()
        for i, line in enumerate(lines):
            timing = TIMING.match(line.strip())
            if timing:
                parts = timing.groups()
                start, end = milliseconds(parts[:4]), milliseconds(parts[4:])
                body = html.unescape(re.sub(r"<[^>]+>|\{\\[^}]+\}", "", " ".join(lines[i+1:])))
                if end > start and body.strip():
                    cues.append((body.strip(), start, end))
                break
    if not cues:
        raise ValueError("No readable subtitle cues. Select another text track or SRT file.")
    return cues


def supplement(matches, cues, settings, project, reviewed):
    result = list(matches)
    for text, a, b in cues:
        candidates = speech.match([(text, a, b)], settings, project.duration, project.edits, set())
        if not candidates:
            continue
        nearby = [m for m in matches if m.start < b and m.end > a]
        missing = [m for m in candidates if not any(m.phrase == n.phrase for n in nearby)]
        if not missing:
            continue
        phrase = ", ".join(dict.fromkeys(m.phrase for m in missing))
        key = f"subtitle:{a}-{b}:{phrase}"
        if key not in reviewed:
            result.append(replace(missing[0], key=key, phrase=phrase,
                                  context=f"Full subtitle cue (adjust timing): {text}"))
    return sorted(result, key=lambda m: m.start)
