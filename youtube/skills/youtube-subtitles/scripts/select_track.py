#!/usr/bin/env python3
"""Select the safest subtitle track from yt-dlp dump-json input."""
import argparse
import json
import sys


LANGUAGE_ALIASES = {
    "zh-CN": ["zh-Hans"],
    "zh-Hans": ["zh-CN"],
    "zh-TW": ["zh-Hant"],
    "zh-Hant": ["zh-TW"],
    "zh": ["zh-Hans", "zh-Hant"],
    "iw": ["he"],
    "he": ["iw"],
    "in": ["id"],
    "id": ["in"],
}


def language_candidates(lang):
    """Return language keys to try, most-specific first and deduped."""
    if not lang:
        return []

    out = [lang]
    base = lang.split("-", 1)[0] if "-" in lang else lang
    if base != lang and base not in out:
        out.append(base)

    for alias in LANGUAGE_ALIASES.get(lang, []):
        if alias not in out:
            out.append(alias)

    if base != lang:
        for alias in LANGUAGE_ALIASES.get(base, []):
            if alias not in out:
                out.append(alias)

    return out


def first_non_empty(candidates, track_map):
    for key in candidates:
        if track_map.get(key):
            return key
    return None


def select_track(data):
    language = data.get("language")
    subtitles = data.get("subtitles") or {}
    automatic_captions = data.get("automatic_captions") or {}

    if language:
        candidates = language_candidates(language)
        for kind, track_map in (("manual", subtitles), ("auto", automatic_captions)):
            key = first_non_empty(candidates, track_map)
            if key:
                return {"subtitle_kind": kind, "subtitle_lang": key}

        return {"subtitle_kind": None, "subtitle_lang": None}

    # Language unknown: a single unambiguous track is safe. Prefer a manual
    # (human-authored) track over auto-captions; require exactly one of its kind.
    non_empty_manual_keys = sorted(key for key, entries in subtitles.items() if entries)
    if len(non_empty_manual_keys) == 1:
        return {"subtitle_kind": "manual", "subtitle_lang": non_empty_manual_keys[0]}

    non_empty_auto_keys = sorted(key for key, entries in automatic_captions.items() if entries)
    if len(non_empty_auto_keys) == 1:
        return {"subtitle_kind": "auto", "subtitle_lang": non_empty_auto_keys[0]}

    return {"subtitle_kind": None, "subtitle_lang": None}


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Read a yt-dlp --dump-json object from stdin and print the selected "
            "subtitle track as JSON."
        )
    )
    return parser.parse_args()


def main():
    parse_args()
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"select_track.py: invalid JSON on stdin: {exc}", file=sys.stderr)
        return 1

    json.dump(select_track(data), sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
