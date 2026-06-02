---
name: things
description: Use when the user wants to manage their Things 3 tasks — list, search, or triage todos and projects; capture new items; complete or cancel them; manage tags and hierarchies; schedule or reschedule; act on whatever they currently have selected in the Things UI; or run bulk operations. Triggers even when the user just says "my todo list", "inbox", "today list", "tasks", or "GTD" without naming Things by name. Distinct from macOS Reminders.
compatibility: macOS only. Requires Things 3 installed; the Things app must be running for selection-aware commands. First use prompts for AppleScript automation permission — run `things doctor` if denied. URL-scheme commands (checklist items, headings, evening) additionally need Things → Settings → General → Enable Things URLs.
---

# Things 3

Manage Things 3 on macOS via a local CLI. Reads and most writes go through AppleScript/JXA (synchronous, returns IDs, surfaces errors). Checklist items and headings — which AppleScript cannot reach — fall back to the Things URL scheme.

Pure macOS stdlib: `/usr/bin/python3` + `/usr/bin/osascript`.

## Operating rules

1. **Read first.** Use `list`, `selected`, `get`, `search` to discover the current state and UUIDs before any write.
2. **Resolve to UUIDs when possible.** Most write commands accept either a UUID or a title; UUIDs are unambiguous. If a name has multiple matches, the CLI returns `{ok: false, error: "multiple matches", candidates: [...]}` — surface candidates to the user and let them pick.
3. **Confirm writes.** Before any `add-*`, `update-*`, `complete`, `cancel`, `move`, `schedule`, `rename-tag`, `set-parent-tag`, `empty-trash`, summarize exactly what will change in plain English. Use `--dry-run` to preview the JXA that would run.
4. **Selection-aware ops.** When the user says "this", "selected", "what I'm looking at", call `things selected` first to see what's selected in the Things UI.

## Output

Every command emits JSON: `{"ok": true, ...}` on success, `{"ok": false, "error": "..."}` on logical failure. Exit code is 0 on success, 1 on failure. Lists return `{items: [...], count: N}`.

## Command reference

Run `things <cmd> --help` for full flags.

| Want to… | Command |
|---|---|
| Inbox / Today / Upcoming / Anytime / Someday / Logbook / Trash | `things list <name>` |
| What's currently selected in the Things UI | `things selected` |
| Projects / Areas / Tags | `things projects [--area NAME]` / `things areas` / `things tags [--with-hierarchy]` |
| Look up by UUID or exact name | `things get <query>` |
| Substring search in titles & notes | `things search "<query>"` |
| Add a todo | `things add-todo --title "Buy milk" --when today --tag Errands` |
| Add a todo under a project | `things add-todo --title "Draft" --list "Q3 Plan"` |
| Add a project | `things add-project --title "Lisbon trip" --area Personal --todo "Book flights" --todo "Hotel"` |
| Update fields | `things update-todo --id <UUID> --title "New" --deadline 2026-06-01 --tag work,urgent` |
| Complete | `things complete "<title or UUID>"` |
| Cancel | `things cancel "<title or UUID>"` |
| Move to a list / project / area | `things move --id <UUID> --to today` (or `anytime`, `someday`, `logbook`, `trash`, or any project/area name) |
| Schedule (start date, not deadline) | `things schedule --id <UUID> --date 2026-05-20` |
| Rename tag everywhere | `things rename-tag --from urgent --to p1` |
| Tag hierarchy | `things set-parent-tag --tag Errands --parent Home` |
| Empty trash / force log completed | `things empty-trash` / `things log-completed` |
| Show Quick Entry panel | `things quick-entry --title "Capture" --autofill` |
| Open list/item in Things UI | `things show <list-name-or-uuid>` |
| Diagnose install / permissions | `things doctor` |

All write commands accept `--dry-run` to print the JXA / URL that would have run without executing.

## URL-scheme specialty

A few commands route through the Things URL scheme instead of AppleScript: `add-todo --checklist`, `add-todo --heading`, and any `--when evening`. These have different setup requirements and don't return UUIDs.

**Before using any of these flags, read [references/url-scheme.md](references/url-scheme.md)** for the full routing table, the required Things setting, and how to recover the new item's UUID after a URL-scheme write.

## Permissions

First run prompts macOS to grant the calling process AppleScript automation permission for Things 3. Click Allow. If denied, run `things doctor` — it identifies the failure mode and tells you where in System Settings to grant access (Privacy & Security → Automation).

## Pitfalls

- `--when` (scheduling) and `--deadline` (the "due date" hexagon in Things) are distinct. Don't conflate them.
- `--when` accepts: `today`, `tomorrow`, `evening`, `anytime`, `someday`, or `YYYY-MM-DD`. `evening` and `upcoming` go through the URL scheme.
- Names with the same title in multiple places are ambiguous. Prefer UUIDs after a `list`/`get` call.
- `things complete "Buy milk"` matches by *exact* name, not substring. Use `things search` for fuzzy lookups.
- The Logbook is huge. `things list logbook` defaults to the most recent 100 items to avoid blowing past tool-output truncation; pass `--limit 0` if the user really wants everything, and filter the JSON downstream.
- AppleScript reads live app state, so newly-created items appear in subsequent reads immediately.

## Examples

Triage selection:
```
things selected | jq '.items[] | {id, name, tags: .tagNames}'
```

Add and immediately schedule:
```
things add-todo --title "Review PR #1234" --when tomorrow --tag work --deadline 2026-05-18
```

Bulk-complete from a search:
```
for id in $(things search "weekly review" | jq -r '.items[].id'); do
  things complete "$id"
done
```

Rename a tag everywhere it's used:
```
things rename-tag --from urgent --to p1
```
