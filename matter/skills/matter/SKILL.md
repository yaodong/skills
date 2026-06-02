---
name: matter
description: Use when the user wants to manage their Matter reading library — save articles, list/search/filter items, triage their queue, manage annotations and tags, archive or favorite items, or query account info. Wraps the Matter CLI. Requires Matter Pro.
compatibility: "Requires the `matter` CLI on PATH and a Matter Pro subscription. First-time use: run `matter login` to authenticate."
metadata:
  author: yaodong
  version: "0.1"
license: MIT
---

# Matter

Drive the Matter reading app from an agent or shell via the official `matter` CLI. The CLI is JSON-first by default, paginates with cursors, and auto-updates. This skill exists to teach the agent the operating rules (auth, rate limits, when to use `--plain`) — not to wrap the CLI in another layer.

## Operating rules

1. **Read first.** Use `matter items list`, `matter items get`, `matter search`, or `matter annotations list` to discover IDs and current state before any write.
2. **Prefer IDs over titles.** Items are `itm_*`, annotations `ann_*`, tags `tag_*`. IDs are unambiguous; titles and URLs are not.
3. **Default to JSON; use `--plain` only for human display.** Pipe JSON to `jq` for filtering.
4. **Confirm destructive writes.** Before any `items delete`, `items update --status archive`, `annotations delete`, `tags delete`, or `tags rename`, summarize what will change in plain English and wait for the user's go-ahead.
5. **Pace bulk operations.** Count the calls vs. the per-minute cap (save: 10, writes: 30, reads: 120 — see `## Rate limits`). If the loop will exceed the cap, insert `sleep` between calls to land under it. Run `matter account` to read your tier's caps from the `rate_limit` field if uncertain.
6. **Respect 429.** On `matter` exit 1 with stderr mentioning "rate limit", "429", or "Retry-After", sleep for the indicated seconds (or 30s if absent) before exactly one retry. Never tight-loop. Bail after the retry and surface the error to the user.

## Auth

Authentication is handled by the CLI, not this skill. To check whether the user is signed in, run `matter account`. If it errors with anything resembling "unauthenticated" / "no token" / "login required", tell the user to run `matter login` once; do not attempt to set tokens yourself. Never echo `MATTER_TOKEN` or any token-shaped string back to the user.

## Output

Every command emits JSON by default:

```json
{ "object": "list", "results": [ ... ], "has_more": true, "next_cursor": "cur_abc123" }
```

`--plain` produces a tabular text format for human display. Errors go to stderr; exit code is `0` on success and `1` on any failure. Always check the exit code before assuming JSON is parseable.

## Rate limits

The Matter API enforces these per-minute caps:

| Operation                         | Cap        |
|-----------------------------------|------------|
| Reads (GET)                       | 120 / min  |
| Writes (POST/PATCH/DELETE)        | 30 / min   |
| Save a URL (`items save`)         | 10 / min   |
| Search                            | 30 / min   |
| Markdown fetch                    | 20 / min   |
| Burst (any operation)             | 5 / sec    |

On `HTTP 429`, the API returns a `Retry-After` value (in seconds). The CLI surfaces these as exit-1 errors on stderr. Per Matter's docs: **do not retry immediately or in a tight loop**. Sleep at least `Retry-After` seconds (or `30` if unspecified) before one retry, then bail. `matter account` exposes your tier's caps under `.rate_limit` (e.g. `read`, `write`, `save`, `markdown`, `search`, `burst`) — useful as a preflight before a bulk op. The CLI does not report remaining quota; budget conservatively and rely on 429 fallback for unexpected ceilings.

## Command reference

Run `matter <cmd> --help` for full flags. All `<id>` placeholders accept the prefixed form (`itm_*`, `ann_*`, `tag_*`).

| Want to…                              | Command |
|---------------------------------------|---------|
| Show account / Pro status / caps      | `matter account` |
| List queue (in reading order)         | `matter items list --status queue --order library_position [--limit N]` |
| List inbox feed                       | `matter items list --status inbox --order inbox_position [--limit N]` |
| List archive (in reading order)       | `matter items list --status archive --order library_position [--limit N]` |
| Filter to favorited articles          | `matter items list --content-type article --favorite` |
| Look up one item                      | `matter items get itm_<id>` |
| Search across the library             | `matter search "<query>" [--type items] [--status queue\|archive]` |
| Save a URL                            | `matter items save --url <url>` |
| Archive / unarchive                   | `matter items update <id> --status archive` / `--status queue` |
| Favorite / unfavorite                 | `matter items update <id> --favorite true` / `--favorite false` |
| Delete an item                        | `matter items delete <id>` |
| List highlights on an item            | `matter annotations list --item <id>` |
| Edit a note on a highlight            | `matter annotations update <ann_id> --note "..."` |
| Delete a highlight                    | `matter annotations delete <ann_id>` |
| List tags                             | `matter tags list` |
| Rename a tag globally                 | `matter tags rename <tag_id> --name "..."` |
| Delete a tag globally                 | `matter tags delete <tag_id>` |
| Add tag to item                       | `matter tags add --item <id> --name "..."` |
| Remove tag from item                  | `matter tags remove --item <id> --tag <tag_id>` |
| Launch interactive TUI                | `matter tui` |

## Pagination

List commands return at most one page. The JSON envelope contains `has_more` and `next_cursor`:

- **One page:** `matter items list --status queue --limit 10`
- **Next page:** `matter items list --status queue --limit 10 --cursor <next_cursor>`
- **All pages at once:** `matter items list --status queue --all` — only do this when you genuinely need everything, since it counts against the read budget (120 / min).

## Pitfalls

- **Default sort is wrong for queues.** `items list` defaults to `--order updated` (last-modified, intended for sync — not user-facing display). For queue/archive pass `--order library_position`; for inbox pass `--order inbox_position`.
- **Pro-only.** The CLI requires a Matter Pro subscription. If `matter account` reports the user lacks Pro, surface that — don't keep issuing API calls hoping it changes.
- **Auto-update one-liner.** The CLI may print `Updated matter to vX.Y.Z.` on stderr at the start of a run. JSON on stdout stays clean; ignore the stderr update line.
- **Archive ≠ delete.** `items update --status archive` moves an item out of the queue but keeps it (and its highlights). `items delete` is destructive.
- **Tag rename / delete are global.** `tags rename` and `tags delete` apply everywhere the tag is used. Confirm with the user before invoking either.
- **Readonly mode.** Toggleable in the TUI settings or via `~/.config/matter/config.json`. If readonly is on, any write will fail — read `~/.config/matter/config.json` if writes start failing inexplicably.

## Examples

Triage today's queue (show, then act):

```bash
matter items list --status queue --order library_position --plain --limit 20
# Pick IDs with the user, then:
matter items update itm_<id> --status archive
```

Search the library:

```bash
matter search "rust async" --type items --plain --limit 10
```

Save a URL:

```bash
matter items save --url "https://example.com/article"
```

Paced bulk save (more than ~10 URLs — stays under the 10/min save cap):

```bash
while IFS= read -r url; do
  matter items save --url "$url"
  sleep 7   # ~8.5/min, comfortably under 10/min
done < urls.txt
```

Dump highlights from one item:

```bash
matter annotations list --item itm_<id> | jq '.results[] | {id, text, note}'
```
