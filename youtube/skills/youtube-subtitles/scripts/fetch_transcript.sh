#!/usr/bin/env bash
# Discover and download the best subtitle track for a YouTube video.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: fetch_transcript.sh <url>

Creates /tmp/capture-youtube.XXXXXX, writes normalized metadata.json, downloads
the selected VTT when available, and prints one JSON object to stdout.

Stdout:
  A single JSON object with run_dir, metadata_path, vtt_path, subtitle_kind,
  subtitle_lang, audio_size_bytes_approx, and normalized metadata fields.

Stderr:
  Diagnostics and underlying yt-dlp/jq/python errors.

Requires:
  yt-dlp, jq, python3
EOF
}

if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
  usage
  exit 0
fi

if [ "$#" -ne 1 ]; then
  usage >&2
  exit 2
fi

URL="$1"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

YTDLP_FLAGS=(
  --no-playlist
  --extractor-args "youtube:skip=translated_subs"
  --quiet --no-warnings
)

RUN_DIR=$(mktemp -d "/tmp/capture-youtube.XXXXXX")
# Remove the temp dir on any failure; the trap is cleared only after the final
# JSON is emitted, so a successful run leaves RUN_DIR in place for the caller.
trap 'rm -rf "$RUN_DIR"' EXIT
RAW=$(yt-dlp "${YTDLP_FLAGS[@]}" --dump-json --skip-download "$URL")

SELECTION=$(printf '%s' "$RAW" | python3 "$SCRIPT_DIR/select_track.py")
SUBTITLE_KIND=$(printf '%s' "$SELECTION" | jq -r '.subtitle_kind // empty')
SUBTITLE_LANG=$(printf '%s' "$SELECTION" | jq -r '.subtitle_lang // empty')

VTT_PATH=""
AUDIO_SIZE=""

if [ -n "$SUBTITLE_KIND" ]; then
  if [ "$SUBTITLE_KIND" = "manual" ]; then
    yt-dlp "${YTDLP_FLAGS[@]}" --write-sub \
      --sub-lang "$SUBTITLE_LANG" --sub-format vtt --skip-download \
      -o "$RUN_DIR/%(id)s.%(ext)s" "$URL" >/dev/null
  else
    yt-dlp "${YTDLP_FLAGS[@]}" --write-auto-sub \
      --sub-lang "$SUBTITLE_LANG" --sub-format vtt --skip-download \
      -o "$RUN_DIR/%(id)s.%(ext)s" "$URL" >/dev/null
  fi

  shopt -s nullglob
  VTT_FILES=("$RUN_DIR"/*.vtt)
  shopt -u nullglob

  if [ "${#VTT_FILES[@]}" -gt 0 ] && [ -s "${VTT_FILES[0]}" ]; then
    VTT_PATH="${VTT_FILES[0]}"
  else
    SUBTITLE_KIND=""
    SUBTITLE_LANG=""
  fi
fi

if [ -z "$VTT_PATH" ]; then
  AUDIO_SIZE=$(yt-dlp "${YTDLP_FLAGS[@]}" --print "%(filesize_approx)s" -f bestaudio "$URL" || true)
fi

METADATA_PATH="$RUN_DIR/metadata.json"
LANG_JSON="null"
if [ -n "$SUBTITLE_LANG" ]; then
  LANG_JSON=$(jq -Rn --arg s "$SUBTITLE_LANG" '$s')
fi

printf '%s' "$RAW" | jq \
  --arg url "$URL" \
  --argjson lang "$LANG_JSON" \
  '{
    video_id: .id,
    title: (.title // ""),
    channel: (.channel // .uploader // ""),
    url: $url,
    duration: .duration,
    upload_date: .upload_date,
    language: $lang,
    chapters: (.chapters // [])
  }' > "$METADATA_PATH"

jq -n \
  --arg run_dir "$RUN_DIR" \
  --arg metadata_path "$METADATA_PATH" \
  --arg vtt_path "$VTT_PATH" \
  --arg audio_size "$AUDIO_SIZE" \
  --arg subtitle_kind "$SUBTITLE_KIND" \
  --arg subtitle_lang "$SUBTITLE_LANG" \
  --slurpfile meta "$METADATA_PATH" \
  '$meta[0] + {
    run_dir: $run_dir,
    metadata_path: $metadata_path,
    vtt_path: (if $vtt_path == "" then null else $vtt_path end),
    audio_size_bytes_approx: (if $audio_size == "" or $audio_size == "NA" then null
                              else ($audio_size | tonumber? // null) end),
    subtitle_kind: (if $subtitle_kind == "" then null else $subtitle_kind end),
    subtitle_lang: (if $subtitle_lang == "" then null else $subtitle_lang end)
  }'

# Success — keep RUN_DIR for the caller.
trap - EXIT
