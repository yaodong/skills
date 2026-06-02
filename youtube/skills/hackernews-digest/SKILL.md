---
name: hackernews-digest
description: |
  Turn one Hacker News item (a news.ycombinator.com/item?id=... discussion
  permalink) into a readable Markdown digest: a Summary, then a Discussion that
  restructures the thread by idea (not by who said what — no usernames) so the
  reader understands the whole conversation without scrolling HN — written like a
  sharp friend who read every comment catching you up on a walk: what matters to
  understand it, not a recital of every point. Ends with a labelled AI commentary
  section (the agent's own take and what the thread missed). Fetches the entire thread via the
  Algolia API (one request) and writes the digest in a subagent. Triggers on a
  bare HN item URL or "hackernews-digest <url>". Not for HN listing/user pages, and
  not a browse-HN API tool.
allowed-tools: Bash, Read, Write, Agent
compatibility: "Requires Python 3 (stdlib only — no third-party packages) and network access to hn.algolia.com / hacker-news.firebaseio.com."
license: MIT
---

# hackernews-digest

Rewrite one Hacker News discussion into a short readable article — themes, where people
agreed, the substantive disagreements, the notable points — without pulling the raw thread
into the main context. The fetch is a deterministic script; the prose rewrite runs in a
subagent. Parallels `youtube-subtitles`.

## Triggers

- A bare HN item permalink: `news.ycombinator.com/item?id=<id>` (also Algolia
  `news/item/<id>` forms and bare `item?id=<id>`).
- `hackernews-digest <url>`, optionally `to <dir>` / `--out <dir>`.

Do **not** use for HN listing pages (`/news`, `/newest`, `/front`, `/ask`, `/show`), user
profile pages, or non-HN URLs. This skill digests a single discussion; it is not a
browse-Hacker-News tool.

For HN polls, the digest covers the comment discussion only — the poll option choices are
not inlined by the one-request API and are not captured.

## Inputs

This skill never hardcodes an output directory. If
invoked standalone with no directory, ask the user where to write before proceeding. Treat
`to <dir>` / `--out <dir>` as directories, never filenames. If the directory is `~` or
starts with `~/`, expand it:

```bash
case "$OUT_DIR" in
  "~"|"~/"*) OUT_DIR="$HOME${OUT_DIR#~}";;
esac
```

When substituting captured values into Bash, single-quote each literal; replace any embedded
single quote with `'\''`.

## Workflow

1. **Resolve inputs.** Get the item URL (or id) and the output directory. If no directory was
   supplied, ask for one. If the user wrote `hackernews-digest` with no URL, ask for one.

2. **Fetch the thread** (do not read the raw thread into the main context). Use the full path
   because Bash calls start at the project root and shell state does not persist:

   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/skills/hackernews-digest/scripts/fetch_thread.py '<url>'
   ```

   The script prints a single JSON object on stdout. Capture these literal values:
   `title`, `author`, `points`, `comment_count`, `story_url` (may be `null` or empty `""`
   for Ask/Show-HN text posts and job posts), `hn_permalink`, `tmp_dir`, `thread_path`.
   Diagnostics go to stderr; on
   non-zero exit, surface stderr verbatim and stop (the script removes its own `tmp_dir` on
   failure). Never auto-install anything.

3. **Prepare the output dir and capture date.**

   ```bash
   mkdir -p '<output_dir>' && date +%F
   ```

   Capture stdout as `capture_date`. If `mkdir` fails (path outside the writable sandbox),
   surface the error and keep `tmp_dir`.

4. **Dispatch the digest subagent.** Read `digest-prompt.md` from this skill directory and
   substitute these placeholders with the captured literals: `{thread_path}`,
   `{output_dir}`, `{capture_date}`, `{title}`, `{author}`, `{points}`, `{comment_count}`,
   `{story_url}`, `{hn_permalink}`. Dispatch with `subagent_type=general-purpose`. The
   subagent reads `thread_path` itself — do not read it in the main context.

5. **Report and clean up.** Print the subagent's one-line result:

   ```text
   wrote <discussion-path> (<N> words)
   ```

   If `story_url` is non-null and non-empty, also report the linked-article URL so the user can capture it separately; this skill does not fetch it:

   ```text
   article: <story_url>  (capture separately)
   ```

   Then remove the temp dir — **only after the subagent has returned**, since it reads
   `thread_path` from inside it:

   ```bash
   rm -rf '<tmp_dir>'
   ```

   If the subagent fails, surface the error and `thread_path`, and keep `tmp_dir` for retry.
