# URL-scheme routing

Most `things` commands use AppleScript/JXA, which returns IDs synchronously and surfaces errors cleanly. A few capabilities are not exposed by AppleScript, so the CLI dispatches a `things:///` URL via `/usr/bin/open` instead.

## When the CLI switches to the URL scheme

The CLI routes through the URL scheme automatically when any of these flags are present:

| Command | Flag | Reason |
|---|---|---|
| `add-todo` | `--checklist <item>` (repeatable) | AppleScript can create todos but cannot create checklist items |
| `add-todo` | `--heading "<title>"` (with `--list "<project>"`) | Headings are URL-scheme-only |
| `add-todo` / `add-project` | `--when evening` | AppleScript has no "evening" target |

All other commands (including non-evening `--when` values like `today`, `tomorrow`, `anytime`, `someday`, or `YYYY-MM-DD` dates) stay on the AppleScript path.

## Setup requirement

URL-scheme commands require:

**Things → Settings → General → Enable Things URLs** = on

If this setting is off, the URL dispatches but Things silently ignores it. `things doctor` flags this.

Pure AppleScript commands do **not** need this setting.

## Response shape differences

| Path | Returns UUID? | Synchronous? |
|---|---|---|
| AppleScript (default) | Yes — `{"ok": true, "id": "..."}` | Yes — created item is visible to subsequent reads immediately |
| URL scheme | **No** — `{"ok": true, "url": "...", "note": "URL-scheme write; UUID not returned"}` | Dispatched, but the new item's UUID is not surfaced |

If the agent needs the new item's UUID after a URL-scheme write, it should immediately follow up with `things search "<title>"` and pick the most recent match.

## Why this split exists

The Things URL scheme is a write-only fire-and-forget interface — it triggers actions in the app but doesn't return data. AppleScript is a richer two-way interface but doesn't expose every feature. Combining both lets the CLI cover the full Things feature surface while preferring the better-behaved path wherever possible.
