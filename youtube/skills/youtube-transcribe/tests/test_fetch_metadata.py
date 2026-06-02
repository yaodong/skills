import json
import os
import shutil
import subprocess
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


def install_fake_ytdlp(tmp_path):
    """Install a fake `yt-dlp` on PATH that returns deterministic metadata."""
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    script = fakebin / "yt-dlp"
    script.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
args=" $* "

if [[ "$args" == *" --dump-json "* ]]; then
  cat <<'JSON'
{"id":"video","title":"Test Video","channel":"Test Channel","duration":42,"upload_date":"20260524","language":"en","chapters":[{"title":"Start","start_time":0.0,"end_time":42.0}],"subtitles":{},"automatic_captions":{}}
JSON
  exit 0
fi

if [[ "$args" == *" --print "* ]]; then
  printf '54321\\n'
  exit 0
fi

echo "unexpected fake yt-dlp args: $*" >&2
exit 9
"""
    )
    script.chmod(0o755)
    return fakebin


def env_with_fake_ytdlp(tmp_path):
    env = os.environ.copy()
    fakebin = install_fake_ytdlp(tmp_path)
    env["PATH"] = f"{fakebin}{os.pathsep}{env['PATH']}"
    return env


def test_fetch_metadata_emits_normalized_json(tmp_path):
    result = subprocess.run(
        [str(SCRIPTS_DIR / "fetch_metadata.sh"), "https://www.youtube.com/watch?v=video"],
        env=env_with_fake_ytdlp(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    try:
        # Control fields
        assert data["run_dir"].startswith("/tmp/capture-youtube.")
        assert Path(data["metadata_path"]).exists()
        assert data["audio_size_bytes_approx"] == 54321
        # Normalized metadata
        assert data["video_id"] == "video"
        assert data["title"] == "Test Video"
        assert data["channel"] == "Test Channel"
        assert data["duration"] == 42
        assert data["upload_date"] == "20260524"
        assert data["chapters"][0]["title"] == "Start"
        # Language is always null from this script (Whisper patches it later)
        assert data["language"] is None
        # The written metadata.json mirrors the language=null invariant
        on_disk = json.loads(Path(data["metadata_path"]).read_text())
        assert on_disk["language"] is None
        assert on_disk["video_id"] == "video"
    finally:
        shutil.rmtree(data["run_dir"], ignore_errors=True)


def test_fetch_metadata_no_args_prints_usage(tmp_path):
    result = subprocess.run(
        [str(SCRIPTS_DIR / "fetch_metadata.sh")],
        env=env_with_fake_ytdlp(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "Usage: fetch_metadata.sh" in result.stderr
