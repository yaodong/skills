# things (agent skill)

Manage Things 3 on macOS from an agent or the command line. AppleScript/JXA does the heavy lifting; the Things URL scheme is used only where AppleScript can't reach (checklist items, headings, `--when evening`).

## Why this exists

- **Zero install.** Pure `/usr/bin/python3` + `/usr/bin/osascript` — both ship with macOS.
- **Writes return IDs.** AppleScript hands back the new UUID synchronously, so the agent doesn't need a search-after-create round-trip.
- **Selection-aware.** `things selected` returns what the user has selected in the Things UI — unique to AppleScript, impossible via URL scheme.
- **Tag hierarchies and rename.** Set parent tags and rename tags everywhere they're used — neither is available via URL scheme.
- **JSON-first.** Every command emits `{"ok": …, …}` for trivial parsing.
- **Code-level dry-run.** Every write supports `--dry-run`, printing the JXA (or URL) that would have run.

## Install

Drop the folder anywhere and invoke `scripts/things`. For Claude Code skill discovery, place at `~/.claude/skills/things/` (or symlink).

```
cp -R things ~/.claude/skills/things
chmod +x ~/.claude/skills/things/scripts/things
```

First invocation triggers the macOS automation-permission prompt for Things 3. Click Allow.

## Quick start

```bash
# reads
scripts/things doctor
scripts/things list inbox
scripts/things list today --limit 10
scripts/things selected
scripts/things projects
scripts/things tags --with-hierarchy
scripts/things search "weekly review"

# writes (add --dry-run to preview)
scripts/things add-todo --title "Buy milk" --when today --tag Errands
scripts/things add-todo --title "Setup" --list "Q3 Plan" --checklist "Step 1" --checklist "Step 2"
scripts/things add-project --title "Lisbon trip" --area Personal --todo "Book flights" --todo "Hotel"
scripts/things complete "Buy milk"
scripts/things move --id <UUID> --to today
scripts/things schedule --id <UUID> --date 2026-05-20
scripts/things rename-tag --from urgent --to p1
scripts/things set-parent-tag --tag Errands --parent Home
scripts/things empty-trash
scripts/things quick-entry --title "Capture" --autofill
```

## Command surface

```
things list <inbox|today|upcoming|anytime|someday|logbook|trash> [--limit N]
things selected
things projects [--area NAME]
things areas
things tags [--with-hierarchy]
things get <uuid-or-name>
things search <query> [--limit N]

things add-todo --title T [--notes N] [--when W] [--deadline YYYY-MM-DD]
                [--tag T ...] [--list NAME] [--heading H] [--checklist C ...] [--dry-run]
things add-project --title T [--notes N] [--when W] [--deadline YYYY-MM-DD]
                   [--tag T ...] [--area A] [--todo TITLE ...] [--dry-run]

things update-todo --id UUID [--title T] [--notes N] [--when W] [--deadline D]
                   [--tag T ...] [--status open|completed|canceled] [--list L] [--dry-run]
things update-project --id UUID [--title T] [--notes N] [--when W] [--deadline D]
                      [--tag T ...] [--status …] [--area A] [--dry-run]

things complete <uuid-or-name> [--dry-run]
things cancel   <uuid-or-name> [--dry-run]
things move --id UUID --to <target> [--dry-run]
things schedule --id UUID --date YYYY-MM-DD [--dry-run]

things rename-tag --from OLD --to NEW [--dry-run]
things set-parent-tag --tag CHILD --parent PARENT [--dry-run]

things empty-trash [--dry-run]
things log-completed [--dry-run]
things quick-entry [--title T] [--notes N] [--autofill] [--dry-run]
things show <target> [--query Q] [--dry-run]

things doctor
```

## Architecture in one paragraph

`scripts/things` is a 4-line bash entrypoint that execs `scripts/things_cli.py` with the system Python 3. The Python CLI is stdlib-only: `argparse` for command routing, `json` for encoding/decoding, `subprocess` for `osascript`/`open`, `urllib.parse` for URL building. Each command function builds a JXA body as a string (with values injected via `json.dumps` so quoting is correct), prepends a shared prelude of serializer helpers, and runs it via `osascript -l JavaScript -e`. JXA's last expression is a `JSON.stringify(...)` envelope which Python parses and re-emits.

For the few capabilities AppleScript can't reach — checklist items, headings, and `--when evening` — the same CLI builds a `things:///` URL and dispatches it with `/usr/bin/open`. URL-scheme writes don't return UUIDs; the response includes a note so the agent knows to search if the ID is needed.

## What's intentionally *not* here

- **Live state, not SQLite.** AppleScript reads from the running app, so newly-created items appear in subsequent reads immediately.
- **No auth token.** AppleScript `update` doesn't need one (the URL scheme would).
- **No bulk command yet.** Compose with shell + `jq` for now. A `bulk <file.json>` may come later if the patterns crystallize.

## Compatibility

- macOS only.
- Tested against Things 3 (Cultured Code) running at `/Applications/Things3.app`.
- Python 3.9+ (uses `dict[str, …]` annotations and `tuple[…] | None`). macOS 12+ ships ≥ 3.9.
