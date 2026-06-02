---
name: youtube-transcribe
description: |
  Transcribe a YouTube video's audio locally using Whisper and produce a
  Markdown article. Requires explicit invocation via
  "youtube-transcribe <url>" or "transcribe <url>". Does NOT auto-activate on
  bare YouTube URLs (use youtube-subtitles for that — it's faster and doesn't
  download audio). Use this skill when (a) the video has no subtitles, or
  (b) you want exact verbatim transcription even though subtitles exist (e.g.,
  music, low-quality auto-captions). Slow: downloads audio and runs Whisper.
allowed-tools: Bash, Read, Write, Agent
compatibility: "Requires Bash 4+, Python 3, yt-dlp, jq, ffmpeg, openai-whisper."
license: MIT
---

# youtube-transcribe

Turn a YouTube video into a Markdown article by downloading its audio and transcribing it locally with Whisper. This is the slow, expensive path; the user invoked it deliberately. Deterministic work lives in `${CLAUDE_PLUGIN_ROOT}/skills/youtube-transcribe/scripts/`; the article rewrite runs in a subagent.

## Triggers

Use this skill ONLY when the user explicitly invokes it:

- `youtube-transcribe <youtube-url>`, optionally followed by `to <dir>` or `--out <dir>`.
- `transcribe <youtube-url>` (shorthand), same optional suffix.

Do NOT use for bare YouTube URLs — `youtube-subtitles` handles those.
Do NOT use for non-YouTube URLs.

## Script Contract

Same conventions as the sibling `youtube-subtitles` skill: scripts print machine-readable results on stdout and diagnostics on stderr. Use the full `${CLAUDE_PLUGIN_ROOT}`-prefixed script paths shown below — `${CLAUDE_PLUGIN_ROOT}` expands to this plugin's install directory — and note that shell state does not persist between calls. When substituting captured values into Bash, single-quote each literal; replace any embedded single quote with `'\''`.

## Workflow

1. Parse the URL and output directory.

If no output directory was supplied, ask the user where to write; do not default to a folder. Treat `to <dir>` and `--out <dir>` as directories, never filenames. If the directory is `~` or starts with `~/`, expand it before quoting:

```bash
case "$OUT_DIR" in
  "~"|"~/"*) OUT_DIR="$HOME${OUT_DIR#~}";;
esac
```

If the user wrote `youtube-transcribe` or `transcribe` without a URL, ask for one.

2. Fetch video metadata (no subtitle attempt).

```bash
${CLAUDE_PLUGIN_ROOT}/skills/youtube-transcribe/scripts/fetch_metadata.sh '<url>'
```

Capture the JSON stdout. Remember these literal values: `run_dir`, `metadata_path`, `audio_size_bytes_approx`, `title`, `duration`.

3. Inform the user about cost, then proceed (no confirmation prompt).

The user invoked `youtube-transcribe` explicitly — that *is* the consent. Show a short pre-flight info line so they can Ctrl-C if they realize the input is unexpectedly large. On a first-ever invocation of a given Whisper model size on this machine, also mention the one-time model download (~150 MB for `base`) so the user understands the extra wait:

```text
Transcribing "<title>" (<duration>s, ~<audio_size_bytes_approx> bytes audio) with Whisper. This may take several minutes.
(First run on this machine? Whisper will also download the model (~150 MB for "base") on top of the audio.)
```

The second line can be omitted if you have evidence the Whisper cache is already populated for the chosen model — e.g., a previous successful run in the same session. When in doubt, include it; an unnecessary heads-up is harmless.

Then run this single Bash invocation (state lives within one shell):

```bash
set -euo pipefail

URL='<url>'
RUN_DIR='<run_dir>'
METADATA_PATH='<metadata_path>'

AUDIO_PATH=$(${CLAUDE_PLUGIN_ROOT}/skills/youtube-transcribe/scripts/fetch_audio.sh "$URL" "$RUN_DIR")
STEM=$(basename "$AUDIO_PATH" .mp3)

whisper "$AUDIO_PATH" --model base --output_format all --output_dir "$RUN_DIR" \
  --verbose False > "$RUN_DIR/whisper.log"

WHISPER_LANG=$(jq -r '.language // empty' "$RUN_DIR/$STEM.json")
if [ -n "$WHISPER_LANG" ]; then
  jq --arg l "$WHISPER_LANG" '.language = $l' "$METADATA_PATH" \
    > "$METADATA_PATH.tmp" && mv "$METADATA_PATH.tmp" "$METADATA_PATH"
fi

CLEANED_PATH=$(${CLAUDE_PLUGIN_ROOT}/skills/youtube-transcribe/scripts/clean_vtt.py "$RUN_DIR/$STEM.vtt" --kind manual --metadata "$METADATA_PATH")
echo "$CLEANED_PATH"
```

Capture stdout as `cleaned_path`. Do not read Whisper JSON or transcript files with the Read tool; they may contain the full transcript.

If `whisper` or `ffmpeg` is not installed, the shell's `command not found` propagates — surface `brew install ffmpeg` and `pip install openai-whisper` per `CLAUDE.md` and stop. Keep `run_dir` for inspection.

4. Prepare the output directory and capture date.

```bash
mkdir -p '<output_dir>' && date +%F
```

Capture stdout as `capture_date`. If `mkdir` fails because the path is outside the writable sandbox, surface the shell error and keep `run_dir` for inspection.

5. Dispatch the subagent.

Read `${CLAUDE_PLUGIN_ROOT}/skills/youtube-transcribe/restructure-prompt.md`. Substitute `{cleaned_path}`, `{metadata_path}`, `{output_dir}`, and `{capture_date}` with the captured literal values, then dispatch the prompt with `subagent_type=general-purpose`.

The subagent reads the transcript and metadata itself. Do not read `cleaned_path` in the main context.

6. Report and clean up.

Print the subagent's one-line result to the user:

```text
wrote <path> (<N> words)
```

Then remove the temp directory:

```bash
rm -rf '<run_dir>'
```

If the subagent fails, surface the error and `cleaned_path`, and keep `run_dir` so the user can retry.
