---
name: youtube-subtitles
description: |
  Turn a YouTube video into a Markdown article using the video's
  existing subtitle tracks. Auto-activates when the user pastes a YouTube
  URL (youtube.com/watch?v=..., youtu.be/..., youtube.com/shorts/...).
  Fast path: no audio download, no local
  transcription. If the video has no subtitle track available, this skill
  reports that and suggests the user run "youtube-transcribe <url>"
  instead.
allowed-tools: Bash, Read, Write, Agent
compatibility: "Requires Bash 4+, Python 3, yt-dlp, jq."
license: MIT
---

# youtube-subtitles

Turn one YouTube video into a readable Markdown article using existing subtitle tracks, without putting the raw transcript into the main context. Deterministic work lives in `${CLAUDE_PLUGIN_ROOT}/skills/youtube-subtitles/scripts/`; the article rewrite runs in a subagent.

## Triggers

Use this skill for:

- A bare YouTube video URL: `youtube.com/watch?v=...`, `youtu.be/...`, or `youtube.com/shorts/...`.
- `youtube-subtitles <youtube-url>`, optionally followed by `to <dir>` or `--out <dir>`.

Do not use it for non-YouTube URLs or YouTube pages without a video id. If the video has no subtitles, this skill stops and recommends `youtube-transcribe <url>`; it does not download audio or run Whisper itself.

## Script Contract

The scripts print machine-readable results on stdout and diagnostics on stderr. Use the full `${CLAUDE_PLUGIN_ROOT}`-prefixed script paths shown below — `${CLAUDE_PLUGIN_ROOT}` expands to this plugin's install directory — and note that shell state does not persist between calls.

When substituting captured values into Bash, single-quote each literal. If a value contains a single quote, replace it with `'\''`.

## Workflow

1. Parse the URL and output directory.

If no output directory was supplied, ask the user where to write; do not default to a folder. Treat `to <dir>` and `--out <dir>` as directories, never filenames. If the directory is `~` or starts with `~/`, expand it before quoting:

```bash
case "$OUT_DIR" in
  "~"|"~/"*) OUT_DIR="$HOME${OUT_DIR#~}";;
esac
```

If the user wrote `youtube-subtitles` without a URL, ask for one.

2. Fetch transcript metadata and a VTT if available.

```bash
${CLAUDE_PLUGIN_ROOT}/skills/youtube-subtitles/scripts/fetch_transcript.sh '<url>'
```

Capture the JSON stdout. Remember these literal values for later steps: `run_dir`, `metadata_path`, `vtt_path`, `audio_size_bytes_approx`, `subtitle_kind`, `subtitle_lang`, `title`, and `duration`.

3. Clean subtitles, or stop if none available.

If `vtt_path` is non-null:

```bash
${CLAUDE_PLUGIN_ROOT}/skills/youtube-subtitles/scripts/clean_vtt.py '<vtt_path>' --kind '<subtitle_kind>' --lang '<subtitle_lang>' --metadata '<metadata_path>'
```

Capture stdout as `cleaned_path`.

If `vtt_path` is null, show:

```text
No subtitles available for "<title>" (duration: <duration>s).
To transcribe the audio locally with Whisper, run: youtube-transcribe <url>
```

Then `rm -rf '<run_dir>'` and stop. This skill never downloads audio or runs Whisper itself.

4. Prepare the output directory and capture date.

```bash
mkdir -p '<output_dir>' && date +%F
```

Capture stdout as `capture_date`. If `mkdir` fails because the path is outside the writable sandbox, surface the shell error and keep `run_dir` for inspection.

5. Dispatch the subagent.

Read `${CLAUDE_PLUGIN_ROOT}/skills/youtube-subtitles/restructure-prompt.md`. Substitute `{cleaned_path}`, `{metadata_path}`, `{output_dir}`, and `{capture_date}` with the captured literal values, then dispatch the prompt with `subagent_type=general-purpose`.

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
