#!/usr/bin/env bash
# fetch_metadata.sh — fetch and normalize video metadata for the Whisper path.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: fetch_metadata.sh <url>

Creates /tmp/capture-youtube.XXXXXX, writes normalized metadata.json, and
prints one JSON object to stdout. Does NOT attempt any subtitle download —
the language field is always emitted as null and patched by the orchestrator
after Whisper detects the language.

Stdout:
  A single JSON object with run_dir, metadata_path, audio_size_bytes_approx,
  and the normalized metadata fields (language is null).

Stderr:
  Diagnostics and underlying yt-dlp/jq errors.

Requires:
  yt-dlp, jq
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
AUDIO_SIZE=$(yt-dlp "${YTDLP_FLAGS[@]}" --print "%(filesize_approx)s" -f bestaudio "$URL" || true)

METADATA_PATH="$RUN_DIR/metadata.json"

printf '%s' "$RAW" | jq \
  --arg url "$URL" \
  '{
    video_id: .id,
    title: (.title // ""),
    channel: (.channel // .uploader // ""),
    url: $url,
    duration: .duration,
    upload_date: .upload_date,
    language: null,
    chapters: (.chapters // [])
  }' > "$METADATA_PATH"

jq -n \
  --arg run_dir "$RUN_DIR" \
  --arg metadata_path "$METADATA_PATH" \
  --arg audio_size "$AUDIO_SIZE" \
  --slurpfile meta "$METADATA_PATH" \
  '$meta[0] + {
    run_dir: $run_dir,
    metadata_path: $metadata_path,
    audio_size_bytes_approx: (if $audio_size == "" or $audio_size == "NA" then null
                              else ($audio_size | tonumber? // null) end)
  }'

# Success — keep RUN_DIR for the caller.
trap - EXIT
