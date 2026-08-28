"""SRT -> ordered list of dialogue entries."""

import re
from dataclasses import dataclass

import pysrt

# Lines that are purely a cue like "[music]", "(applause)", "♪ ... ♪" or empty
# after stripping punctuation are treated as non-dialogue: no TTS, silent window.
_NON_DIALOGUE_RE = re.compile(
    r"^[\s\[\(\{♪\-–—]*[\[\(\{♪].*?[\]\)\}♪][\s\]\)\}♪\-–—]*$"
)


def _is_non_dialogue(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if _NON_DIALOGUE_RE.match(stripped):
        return True
    return False


@dataclass
class DialogueEntry:
    index: int
    start: float  # seconds
    end: float    # seconds
    text: str
    is_non_dialogue: bool

    @property
    def duration(self) -> float:
        return self.end - self.start


def _to_seconds(t: pysrt.SubRipTime) -> float:
    return t.hours * 3600 + t.minutes * 60 + t.seconds + t.milliseconds / 1000.0


def parse_srt(path: str) -> list[DialogueEntry]:
    subs = pysrt.open(path)
    entries: list[DialogueEntry] = []
    for sub in subs:
        text = " ".join(line.strip() for line in sub.text.splitlines()).strip()
        entries.append(
            DialogueEntry(
                index=sub.index,
                start=_to_seconds(sub.start),
                end=_to_seconds(sub.end),
                text=text,
                is_non_dialogue=_is_non_dialogue(text),
            )
        )
    entries.sort(key=lambda e: e.start)
    return entries


def find_overlaps(entries: list[DialogueEntry]) -> list[tuple[DialogueEntry, DialogueEntry]]:
    """Return pairs of consecutive entries whose time windows overlap."""
    overlaps = []
    for a, b in zip(entries, entries[1:]):
        if b.start < a.end:
            overlaps.append((a, b))
    return overlaps
