# matter (agent skill)

An agent-facing skill for the [Matter](https://getmatter.com) reading app. Teaches an AI agent how to drive the official `matter` CLI: auth, rate-limit pacing, when to use `--plain`, and the command surface for items, annotations, and tags.

This skill is intentionally thin. The `matter` CLI is already polished, JSON-first, and auto-updates — wrapping it in our own Python would duplicate work and add a layer to bypass when debugging. What was missing was the prompt-knowledge layer: the conventions an agent needs to use the CLI well. That's what `SKILL.md` is.

## Install

This skill ships in the **`capture`** plugin of the
[commonplace-skills](https://github.com/yaodong/commonplace-skills) marketplace.
In Claude Code:

```
/plugin marketplace add yaodong/commonplace-skills
/plugin install capture@commonplace
```

To use it standalone (or in another [agentskills.io](https://agentskills.io)-compatible
client), drop the `matter/` folder where your client looks for skills — e.g.
`~/.claude/skills/matter` (Claude Code) or `.agents/skills/matter` (agentskills.io default).

## Prerequisites

- The Matter CLI on PATH. Install: `curl -fsSL https://cli.getmatter.com/install.sh | sh` (macOS/Linux) or `irm https://cli.getmatter.com/install.ps1 | iex` (Windows).
- A **Matter Pro** subscription.
- One-time auth: `matter login` (opens a browser to copy the API token).

## Source of truth

`SKILL.md` is what the agent reads. Anything in this README is for humans browsing the repo.

## Format

Conforms to the [agentskills.io](https://agentskills.io/specification) skill format: `name`, `description`, optional `license`, `compatibility`, and `metadata` frontmatter; Markdown body under 500 lines.
