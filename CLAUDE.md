# CLAUDE.md

This repo is a Claude Code plugin marketplace: it packages skills into installable plugins. It is not an application — no build step, no runtime, no repo-wide test runner. A few skills ship `pytest` suites under `<plugin>/skills/<skill>/tests/`; run those when you touch that skill's scripts.

Make small, focused changes that keep plugin manifests, skill directories, and marketplace registration consistent.

## Non-negotiables

- Never push. When asked to commit, commit locally and stop — the user pushes.
- Never stage caches or credentials: `.env`, `credentials*`, `.cache.toml`, and the like.
- Skills live under `<plugin>/skills/<skill-name>/` — never at the repo root.
- `marketplace.json` registers plugins, not individual skills. Adding a skill to an existing plugin does not touch it.
- Don't copy skills into `~/.claude/skills/`. Repo-backed skills are activated by symlink (see [Activation](#activation)).

## Layout

Each top-level directory is one plugin:

```text
<plugin>/
  .claude-plugin/plugin.json
  skills/
    <skill-name>/
      SKILL.md
      README.md / references/ / scripts/ / evals/   # all optional
```

Current plugins: `matter`, `things`, `conventional-commit` (single-skill each) and `youtube` (three skills). The root `.claude-plugin/marketplace.json` lists every plugin; each entry's `name` and `source` must match the plugin directory.

### One plugin or many?

A plugin is the unit a user installs — they cannot cherry-pick individual skills out of one. So:

- Independent, unrelated skills each get their **own** plugin (e.g. `matter`, `things`), even when single-skill.
- Skills that form one workflow **group** into a single plugin (e.g. `youtube`).

## Activation

Claude Code loads active skills from `~/.claude/skills/<skill-name>/`. Repo-backed skills are exposed by symlinking that path to the nested skill directory:

```text
~/.claude/skills/things            -> ~/.config/skills/things/skills/things
~/.claude/skills/youtube-subtitles -> ~/.config/skills/youtube/skills/youtube-subtitles
```

- The symlink name matches the skill directory and the `SKILL.md` `name`, not the plugin name.
- Multi-skill plugins get one symlink per skill.
- Not every local skill is repo-backed: a machine-local skill (e.g. `converge`) may be a real directory in `~/.claude/skills/`. Don't convert it to a symlink unless asked.

## SKILL.md

Every skill starts with YAML frontmatter:

```yaml
---
name: <kebab-case>            # must equal the skill directory name
description: <activation triggers, e.g. "Use when the user wants to…">
# optional: license, compatibility, allowed-tools, metadata.author, metadata.version
---
```

- Write `description` as activation triggers — it is what Claude matches on.
- Put setup or credential needs in `compatibility`.
- Use `allowed-tools` only to constrain tool access.

Write skills for an agent, not as marketing copy:

- Spend words on what the agent doesn't already know: conventions, exact commands, fragile ordering, API quirks, failure modes.
- Lead with a gotchas section when behavior depends on environment-specific facts.
- Keep `SKILL.md` under ~500 lines / 5k tokens; move long examples and reference detail into `references/` or `scripts/`, and tell the agent when to load them.
- For non-trivial skill work, consult <https://agentskills.io/skill-creation/best-practices.md> (and the `writing-skills` skill, if installed).

## Evals

Non-trivial skills include `skills/<skill>/evals/evals.json` to tune activation:

- `should_trigger`: direct requests and realistic phrasing.
- `should_not_trigger`: near-misses and unrelated tasks.
- Update evals whenever `description` changes. See `things/` or `matter/` for the shape.

## Common tasks

- **Add a skill to a plugin:** create `skills/<name>/SKILL.md` (plus optional `references/` / `scripts/` / `evals/`); no marketplace edit; symlink it if it should be active locally.
- **Add a plugin:** new top-level dir + `.claude-plugin/plugin.json` + at least one skill, then register it in `marketplace.json`.
- **Edit a skill:** read `SKILL.md` first; keep the directory name and `name` in sync; update evals if triggers change; validate any touched JSON/YAML.

Local helpers `/new-skill` and `/validate-marketplace` (if installed) scaffold and check these conventions; they live outside this repo.

## Validation

No CI — validate what you touch:

- `jq . <file>` on every JSON manifest you edit.
- `SKILL.md` frontmatter is valid YAML and `name` matches the directory.
- New plugins are registered in `marketplace.json`; existing-plugin edits don't add stray entries.
- If the skill has `tests/`, run `pytest <plugin>/skills/<skill>/tests/` (fixtures are co-located; there is no repo-wide pytest config).

## Commits

Conventional Commits, scoped to the affected plugin or skill:

```text
feat(youtube): add transcribe skill
docs(readme): fix install command
```

Cover every significant change; stay concise. Before committing, inspect `git diff --cached` and stop if you see anything sensitive:

- Secrets or tokens: API/OAuth tokens, passwords, `.env`, `credentials*`, `.cache.toml`.
- Personal data: emails, usernames beyond the repo author, org/account IDs, private instance URLs.
- Absolute machine paths: `/Users/<you>/…` — use `~` or relative paths instead.

Redact or unstage it and tell the user; don't commit around it. Never push.
