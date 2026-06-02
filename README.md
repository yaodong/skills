# Skills

A personal collection of [Claude Code](https://docs.claude.com/en/docs/claude-code) skills.

> [!NOTE]
> These are my personal skills, shared as-is. They're tuned to my own tools and workflow, so rather than depending on this repo directly, I'd suggest copying the skills you like into your own setup and customizing them to fit yours.

## Skills

| Skill | Description |
|-------|-------------|
| [`matter`](matter/skills/matter/) | Manage your Matter reading library — save, search, triage, annotate, tag. Wraps the Matter CLI (Matter Pro). |
| [`things`](things/skills/things/) | Manage Things 3 tasks — list, search, capture, schedule, bulk-edit. macOS only. |
| [`conventional-commit`](conventional-commit/skills/conventional-commit/) | Write and validate Conventional Commits messages. |
| [`youtube-subtitles`](youtube/skills/youtube-subtitles/) | YouTube video → Markdown article from existing subtitles — fast, no download. |
| [`youtube-transcribe`](youtube/skills/youtube-transcribe/) | YouTube video → Markdown article via local Whisper — for videos without subtitles. |
| [`hackernews-digest`](youtube/skills/hackernews-digest/) | Hacker News discussion → short Markdown digest. |

## Install

Copy any skill into your own setup — a skill is just its `SKILL.md` folder:

```
cp -R things/skills/things ~/.claude/skills/things
```

The repo is also packaged as a Claude Code plugin marketplace if you'd rather install whole plugins (`matter`, `things`, `conventional-commit`, `youtube`):

```
/plugin marketplace add <repo-url>
/plugin install youtube@yaodong-skills
```

## License

[MIT](LICENSE).
