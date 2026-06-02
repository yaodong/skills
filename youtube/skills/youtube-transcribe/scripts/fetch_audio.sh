#!/usr/bin/env bash
# Download a YouTube video's audio as MP3 for the Whisper branch.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: fetch_audio.sh <url> <run_dir>

Downloads one YouTube video's audio as MP3 into <run_dir>.

Stdout:
  Absolute path of the produced .mp3 file.

Stderr:
  Diagnostics and underlying yt-dlp/ffmpeg errors.

Requires:
  yt-dlp, ffmpeg
EOF
}

if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
  usage
  exit 0
fi

if [ "$#" -ne 2 ]; then
  usage >&2
  exit 2
fi

URL="$1"
RUN_DIR="$2"

if [ ! -d "$RUN_DIR" ]; then
  echo "fetch_audio.sh: run_dir does not exist: $RUN_DIR" >&2
  exit 1
fi

YTDLP_FLAGS=(
  --no-playlist
  --extractor-args "youtube:skip=translated_subs"
  --quiet --no-warnings
)

yt-dlp "${YTDLP_FLAGS[@]}" -x --audio-format mp3 \
  -o "$RUN_DIR/%(id)s.%(ext)s" "$URL" >/dev/null

shopt -s nullglob
MP3_FILES=("$RUN_DIR"/*.mp3)
shopt -u nullglob

if [ "${#MP3_FILES[@]}" -eq 0 ]; then
  echo "fetch_audio.sh: no .mp3 produced in $RUN_DIR" >&2
  exit 1
fi

MP3="${MP3_FILES[0]}"
if [ ! -s "$MP3" ]; then
  echo "fetch_audio.sh: produced MP3 is empty: $MP3" >&2
  exit 1
fi

cd "$(dirname "$MP3")"
printf '%s\n' "$(pwd -P)/$(basename "$MP3")"
