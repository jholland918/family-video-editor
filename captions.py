"""Match subtitle occurrences to speech, using local alignment for missing words."""
import html
import re
from bisect import bisect_left
from collections import Counter
from statistics import median

from editor import Suggestion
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


def estimate_offset(cues, words):
    """Require three independent, unique, consistent phrase anchors."""
    text = [token for word, _, _ in words for token in speech.tokens(word)]
    starts = [a for word, a, _ in words for _ in speech.tokens(word)]
    grams = list(zip(text, text[1:], text[2:]))
    counts = Counter(grams)
    anchors = {g: starts[i] for i, g in enumerate(grams) if counts[g] == 1}
    # Only cue starts have a timestamp. Interior phrases would bias the offset.
    heads = [(tuple(speech.tokens(t)[:3]), a) for t, a, _ in cues]
    frequencies = Counter(g for g, _ in heads)
    offsets = [anchors[g]-a for g, a in heads if g in anchors and frequencies[g] == 1]
    if len(offsets) < 3:
        return 0
    center = median(offsets)
    agree = [v for v in offsets if abs(v-center) <= 500]
    if len(agree) < max(3, len(offsets)*0.65):
        return 0
    shift = round(median(agree))
    return shift if 350 <= abs(shift) <= 120000 else 0


def align(tokens, words, start, end):
    """Longest ordered token match, preferring the nearest position for repeats."""
    previous = [(0, 0, ())] * (len(words)+1)
    for i, token in enumerate(tokens):
        current = [(0, 0, ())]
        center = start + (end-start)*(i+0.5)/len(tokens)
        for j, (word, a, b) in enumerate(words):
            best = max(previous[j+1], current[-1])
            if word == token:
                n, err, pairs = previous[j]
                best = max(best, (n+1, err-abs(center-(a+b)/2), pairs+((i, j),)))
            current.append(best)
        previous = current
    return dict(previous[-1][2])


def supplement(matches, cues, settings, project, reviewed, words=(), shift=0):
    result = list(matches)
    lookup = speech.families(settings["words"])
    spoken = [(t, a, b) for word, a, b in words for t in speech.tokens(word)]
    starts = [a for _, a, _ in spoken]
    used = set()
    # Account for previously dismissed or saved words too, so a caption doesn't
    # reintroduce them just because they disappeared from the current queue.
    recognized = speech.match(words, dict(settings, padding=0), project.duration, [], set()) if words else matches
    by_phrase = {}
    for m in recognized:
        by_phrase.setdefault(m.phrase, []).append(m)
    for text, original_a, original_b in cues:
        a, b = max(0, original_a+shift), min(project.duration, original_b+shift)
        if b <= a:
            continue
        tokens = speech.tokens(text)
        occurrences = list(speech.occurrences([(t, a, b) for t in tokens], lookup))
        if not occurrences:
            continue
        nearby = spoken[bisect_left(starts, a-200):bisect_left(starts, b+200)]
        links = align(tokens, nearby, a, b)
        # Pair the best-supported occurrence first, even if it is later in the cue.
        choices = []
        for i, j, phrase in occurrences:
            center = a + (b-a)*(i+j)/(2*len(tokens))
            for m in by_phrase.get(phrase, []):
                if m.start >= b or m.end <= a or id(m) in used:
                    continue
                anchored = any(k in links and m.start <= nearby[links[k]][1] < m.end for k in range(i, j))
                choices.append((not anchored, abs(center-(m.start+m.end)/2), i, m))
        paired = set()
        for _, _, index, m in sorted(choices, key=lambda pair: pair[:3]):
            if index not in paired and id(m) not in used:
                paired.add(index)
                used.add(id(m))
        legacy = f"subtitle:{original_a}-{original_b}:" + ", ".join(dict.fromkeys(p for _, _, p in occurrences))
        for i, j, phrase in occurrences:
            key = f"cue:{original_a}-{original_b}:{i}:{phrase}"
            if i in paired or key in reviewed or legacy in reviewed:
                continue
            left = max((k for k in links if k < i), default=-1)
            right = min((k for k in links if k >= j), default=len(tokens))
            x = max(a, nearby[links[left]][2]) if left >= 0 else a
            y = min(b, nearby[links[right]][1]) if right < len(tokens) else b
            estimate = (bool(links) or len(occurrences) > 1) and y-x >= 50
            if estimate:
                step = (y-x)/(right-left-1)
                lo, hi = round(x + (i-left-1)*step), round(x + (j-left-1)*step)
            else:
                lo, hi = a, b
            if any(e.action in ("Mute", "Skip") and e.start <= lo and e.end >= hi
                   for e in project.edits):
                continue
            start, end = speech.padded(lo, hi, settings, project.duration,
                                       x if estimate else None,
                                       y if estimate else None)
            label = "Estimated subtitle timing" if estimate else "Full subtitle cue"
            result.append(Suggestion(key, start, end, phrase, f"{label} (check timing): {text}"))
    return sorted(result, key=lambda m: m.start)
