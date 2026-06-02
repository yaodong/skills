import json
import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).parent.parent / "scripts" / "select_track.py"


def run_select(fixture_path):
    payload = fixture_path.read_text()
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=payload,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_select_track_help():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "yt-dlp --dump-json" in result.stdout


def test_english_video_picks_manual_en(dump_json_dir):
    out = run_select(dump_json_dir / "english-with-subs.json")
    assert out == {"subtitle_kind": "manual", "subtitle_lang": "en"}


def test_en_us_normalizes_to_en(dump_json_dir):
    out = run_select(dump_json_dir / "language-alias-en-us.json")
    assert out == {"subtitle_kind": "manual", "subtitle_lang": "en"}


def test_zh_cn_aliases_to_zh_hans(dump_json_dir):
    out = run_select(dump_json_dir / "language-alias-zh-cn.json")
    assert out == {"subtitle_kind": "manual", "subtitle_lang": "zh-Hans"}


def test_null_language_selects_single_auto_track(dump_json_dir):
    out = run_select(dump_json_dir / "null-language-auto-preferred.json")
    assert out == {"subtitle_kind": "auto", "subtitle_lang": "de"}


def test_null_language_rejects_ambiguous_auto_tracks(dump_json_dir):
    out = run_select(dump_json_dir / "null-language-multiple-auto-rejected.json")
    assert out == {"subtitle_kind": None, "subtitle_lang": None}


def test_null_language_selects_single_manual(dump_json_dir):
    out = run_select(dump_json_dir / "null-language-manual-preferred.json")
    assert out == {"subtitle_kind": "manual", "subtitle_lang": "en"}


def test_non_english_does_not_fall_back_to_english(dump_json_dir):
    out = run_select(dump_json_dir / "non-english-no-en-fallback.json")
    assert out == {"subtitle_kind": None, "subtitle_lang": None}


def test_non_english_prefers_original_over_english(dump_json_dir):
    out = run_select(dump_json_dir / "non-english-prefers-original.json")
    assert out == {"subtitle_kind": "manual", "subtitle_lang": "zh-Hans"}
