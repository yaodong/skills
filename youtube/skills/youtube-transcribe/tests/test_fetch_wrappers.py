import json
import os
import shutil
import subprocess
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
ROOT = SCRIPTS_DIR.parents[3]


def install_fake_ytdlp(tmp_path):
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    script = fakebin / "yt-dlp"
    script.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

find_output_template() {
  local previous=""
  for arg in "$@"; do
    if [ "$previous" = "-o" ]; then
      printf '%s\\n' "$arg"
      return 0
    fi
    previous="$arg"
  done
  return 1
}

args=" $* "

if [[ "$args" == *" --dump-json "* ]]; then
  if [[ "$*" == *"nosubs"* ]]; then
    cat <<'JSON'
{"id":"video","title":"No Subs","channel":"Test Channel","duration":42,"upload_date":"20260523","language":null,"chapters":[],"subtitles":{},"automatic_captions":{}}
JSON
  else
    cat <<'JSON'
{"id":"video","title":"Manual Subs","channel":"Test Channel","duration":42,"upload_date":"20260523","language":"en","chapters":[{"title":"Start","start_time":0.0,"end_time":42.0}],"subtitles":{"en":[{"ext":"vtt"}]},"automatic_captions":{}}
JSON
  fi
  exit 0
fi

if [[ "$args" == *" --write-sub "* || "$args" == *" --write-auto-sub "* ]]; then
  template=$(find_output_template "$@")
  dir="${template%/*}"
  mkdir -p "$dir"
  printf 'WEBVTT\\n\\n00:00:00.000 --> 00:00:02.000\\nhello world\\n' > "$dir/video.en.vtt"
  exit 0
fi

if [[ "$args" == *" --print "* ]]; then
  printf '12345\\n'
  exit 0
fi

if [[ "$args" == *" -x "* ]]; then
  template=$(find_output_template "$@")
  dir="${template%/*}"
  mkdir -p "$dir"
  printf 'fake mp3\\n' > "$dir/video.mp3"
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


def test_fetch_audio_prints_mp3_path(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    result = subprocess.run(
        [
            str(SCRIPTS_DIR / "fetch_audio.sh"),
            "https://www.youtube.com/watch?v=manual",
            str(run_dir),
        ],
        cwd=ROOT,
        env=env_with_fake_ytdlp(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    mp3_path = Path(result.stdout.strip())
    assert mp3_path == run_dir / "video.mp3"
    assert mp3_path.read_text() == "fake mp3\n"
