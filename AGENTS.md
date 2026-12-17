# AGENTS.md — OpenCode PR Review & Standards Harness

Reusable OpenCode agents, slash commands (`/PR-review`, `/review-standards`), stdlib-only PR review backend, and stack-agnostic engineering standards (`FUNC`, `SEC`, `PERF`, `REF`).

## Verification commands (run from repo root)

```sh
python3 -m unittest discover -s .opencode -p 'test_*.py'
python3 -m unittest discover -s .opencode/skills/pr-standards-review/scripts -p 'test_*.py'
python3 -m unittest discover -s standards -p 'test_*.py'
python3 .opencode/model_config.py status
```

## Architecture & entrypoints

- [`.opencode/model_config.py`](.opencode/model_config.py) — Single source of truth for agent model presets (`free`, `free-deepseek`, `free-gemma`, `hybrid`, `triad`, `gemini`, `inherit`) and variant validation.
- [`.opencode/agents/`](.opencode/agents/) — Read-only PR review orchestrator (`pr-review-lead`) and specialized subagents (`pr-review-scout`, `pr-standards-reviewer-{func,sec,perf,ref}`, `pr-standards-merger`, `standards-reviewer`).
- [`.opencode/commands/`](.opencode/commands/) — Slash commands (`/PR-review`, `/review-standards`).
- [`.opencode/skills/`](.opencode/skills/) — `pr-standards-review` transport backend and `review-core` shared rubric.
- [`standards/README.md`](standards/README.md) — Authoritative engineering standards; regenerate [`standards/standards-checklist.xlsx`](standards/standards-checklist.xlsx) via `python3 standards/build_checklist.py` after any Markdown edit.

## Hard boundaries (do not violate)

- **Stdlib-only runtime scripts:** `.opencode/skills/pr-standards-review/scripts/` must use Python stdlib only (only offline `standards/build_checklist.py` uses `openpyxl`).
- **Never weaken permissions or gates:** Preserve `.env*`, SSH, and `gh` credential denies, the `ask` gate on `pr_review.py publish --confirm`, read-only `edit: deny` across all review agents, and unit tests.
