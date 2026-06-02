#!/usr/bin/env python3
"""VTT cleanup for the YouTube article capture workflow.

Parses a WebVTT file into Cue tuples and emits a single plain-text file
with optional inline chapter markers. Used by both youtube-subtitles and
youtube-transcribe; the two copies must stay byte-identical (see header
comment below).
"""
# kept byte-identical with the sibling youtube-* skill's copy
import argparse
from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import sys


TIMING_RE = re.compile(
    r"(?P<start>(?:\d+:)?\d{2}:\d{2}\.\d{3})\s+-->\s+"
    r"(?P<end>(?:\d+:)?\d{2}:\d{2}\.\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")
NO_WHITESPACE_SCRIPT_RE = re.compile(
    r"[\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff\u0e00-\u0e7f\u0e80-\u0eff\u1000-\u109f]"
)


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def timestamp_to_seconds(value):
    parts = value.split(":")
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours = "0"
        minutes, seconds = parts
    else:
        raise ValueError(f"invalid VTT timestamp: {value}")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def clean_cue_text(lines):
    text = " ".join(line.strip() for line in lines)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    return " ".join(text.split())


def parse_vtt(text):
    cues = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        match = TIMING_RE.search(line)
        if not match:
            i += 1
            continue

        start = timestamp_to_seconds(match.group("start"))
        end = timestamp_to_seconds(match.group("end"))
        i += 1
        body = []
        while i < len(lines) and lines[i].strip():
            body.append(lines[i])
            i += 1
        cleaned = clean_cue_text(body)
        if cleaned:
            cues.append(Cue(start=start, end=end, text=cleaned))
        i += 1
    return cues


def detect_mode(cues, lang=None):
    sample = "".join(cue.text for cue in cues)
    non_ws = [ch for ch in sample if not ch.isspace()]
    if not non_ws:
        if lang and lang.split("-", 1)[0] in {"zh", "ja", "th", "lo", "my"}:
            return "char"
        return "word"

    no_ws_count = sum(1 for ch in non_ws if NO_WHITESPACE_SCRIPT_RE.match(ch))
    return "char" if no_ws_count / len(non_ws) > 0.5 else "word"


def tokenize(text, mode):
    if mode == "char":
        return [ch for ch in text if not ch.isspace()]
    return text.split()


def longest_overlap(existing, current):
    max_len = min(len(existing), len(current))
    for size in range(max_len, 0, -1):
        if existing[-size:] == current[:size]:
            return size
    return 0


def load_chapters(metadata_path):
    if not metadata_path:
        return []
    with Path(metadata_path).open() as fh:
        data = json.load(fh)
    chapters = data.get("chapters") or []
    normalized = []
    for chapter in chapters:
        try:
            start_time = float(chapter.get("start_time", 0))
        except (TypeError, ValueError):
            start_time = 0.0
        normalized.append({"start_time": start_time})
    return sorted(normalized, key=lambda item: item["start_time"])


def process_cues(cues, kind, mode, chapters):
    tokens = []
    markers = []
    chapter_idx = 0
    previous_end = None

    for cue in cues:
        while chapter_idx < len(chapters) and chapters[chapter_idx]["start_time"] <= cue.start:
            markers.append((len(tokens), chapter_idx + 1))
            chapter_idx += 1

        cue_tokens = tokenize(cue.text, mode)
        # Merge when this cue is adjacent to OR overlaps the previous one.
        # Real YouTube auto-captions use *adjacent* cues (cue.start == prev.end)
        # with each caption line repeated across consecutive cues (the rolling
        # two-line display plus tiny confirmation cues). A strict `<` check never
        # fires on that structure, leaving 2-3x duplicated text. `<=` catches the
        # adjacent case while still skipping cues separated by a real time gap,
        # which preserves legitimate repeated words across genuine pauses
        # (see the auto-boundary-repeat fixture).
        if kind == "auto" and previous_end is not None and cue.start <= previous_end:
            overlap = longest_overlap(tokens, cue_tokens)
            tokens.extend(cue_tokens[overlap:])
        else:
            tokens.extend(cue_tokens)

        previous_end = cue.end

    while chapter_idx < len(chapters):
        markers.append((len(tokens), chapter_idx + 1))
        chapter_idx += 1

    return tokens, markers


def emit_cleaned(tokens, markers, mode):
    offset_to_markers = {}
    for offset, index in markers:
        offset_to_markers.setdefault(offset, []).append(index)

    pieces = []
    for offset in range(len(tokens) + 1):
        for index in offset_to_markers.get(offset, []):
            pieces.append(f"[[CHAPTER:{index}]]")
        if offset < len(tokens):
            pieces.append(tokens[offset])

    separator = "" if mode == "char" else " "
    cleaned = separator.join(pieces)
    if mode == "word":
        cleaned = " ".join(cleaned.split())
    return cleaned


def parse_args():
    parser = argparse.ArgumentParser(
        description="Clean a WebVTT file to plain text and optional chapter markers."
    )
    parser.add_argument("vtt_path", help="Path to the WebVTT file to clean")
    parser.add_argument("--kind", choices=("manual", "auto"), required=True)
    parser.add_argument("--lang", help="Optional language code hint")
    parser.add_argument("--metadata", help="Optional metadata JSON with chapters")
    return parser.parse_args()


def main():
    args = parse_args()
    vtt_path = Path(args.vtt_path)
    if not vtt_path.exists():
        print(f"clean_vtt.py: VTT file not found: {vtt_path}", file=sys.stderr)
        return 1

    try:
        cues = parse_vtt(vtt_path.read_text())
        chapters = load_chapters(args.metadata)
        mode = detect_mode(cues, args.lang)
        tokens, markers = process_cues(cues, args.kind, mode, chapters)
        cleaned = emit_cleaned(tokens, markers, mode)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"clean_vtt.py: {exc}", file=sys.stderr)
        return 1

    out_path = (vtt_path.parent / "cleaned.txt").resolve()
    out_path.write_text(cleaned + ("\n" if cleaned else ""))
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
