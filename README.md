# OpenCode PR Review & Engineering Standards

Reusable, stack-agnostic [OpenCode](https://opencode.ai) configuration for multi-agent **PR Standards Review** (`/PR-review` & `/review-standards`) backed by four engineering standards (`FUNC`, `SEC`, `PERF`, `REF`) and a cryptographically gated human-approval workflow.

## Highlights

- **4-Domain Parallel Review Fan-Out:** Coordinates specialized read-only reviewers for **Functional Correctness (`FUNC-*`)**, **Security (`SEC-*`)**, **Performance (`PERF-*`)**, and **Refactoring & Code Quality (`REF-*`)**, plus a deterministic **Merger** (`pr-standards-merger`) and **Caller/Risk Scout** (`pr-review-scout`).
- **Human-in-the-Loop Publishing Gate:** Nothing is ever posted automatically. `pr_review.py publish` previews exact inline vs. summary findings first; `--confirm` is cryptographically bound to the previewed findings + checklist state at the current PR `head` and guarded by an OpenCode `ask` permission gate.
- **Advisory Only:** Never approves, merges, closes, labels, pushes, or edits repository code.
- **Remote GitHub PRs & Offline `--local` Mode:** Review any GitHub PR (`#123`, URL, `owner/repo#N`, or current branch) without checking out the branch (`refs/pr-review/pr/<n>`), or pass `--local` to audit uncommitted working-tree changes offline without calling GitHub.
- **Token-Lean Scoped Checklists:** `standards/standards-checklist.xlsx` (~369 rules across OWASP Top 10:2025, OWASP API Top 10, PostgreSQL/Core Web Vitals, Refactoring.Guru, and Terraform) is automatically filtered to changed file paths and split into per-specialist checklists (`checklist-{func,sec,perf,ref}.md`).
- **100% `$0` Free Models by Default:** Ships pre-configured with verified `$0` free models across 4 distinct model families for high performance, low latency, and independent cross-family auditing (switchable in one command via `.opencode/model_config.py`).

## Repository Structure

| Path | Purpose |
|---|---|
| [`.opencode/commands/PR-review.md`](.opencode/commands/PR-review.md) | `/PR-review [pr \| --local]` slash command (routes through `pr-review-lead`) |
| [`.opencode/commands/review-standards.md`](.opencode/commands/review-standards.md) | `/review-standards [scope]` read-only local standards audit |
| [`.opencode/agents/`](.opencode/agents/) | `pr-review-lead`, `pr-review-scout`, `pr-standards-reviewer-{func,sec,perf,ref}`, `pr-standards-merger`, and `standards-reviewer` |
| [`.opencode/skills/pr-standards-review/`](.opencode/skills/pr-standards-review/) | Stdlib-only Python backend (`pr_review.py`) for GitHub PR diffing, line anchoring, checklist attestation, previewing, posting, and delta re-review polling |
| [`.opencode/skills/review-core/`](.opencode/skills/review-core/) | Shared review rubric, finding format, severity ladder, and human-approval contract |
| [`.opencode/model_config.py`](.opencode/model_config.py) | Central model preset manager (`free`, `free-deepseek`, `free-gemma`, `hybrid`, `triad`, `gemini`, `inherit`) |
| [`standards/`](standards/) | Stack-agnostic Functional, Security, Performance, and Refactoring standards + `standards-checklist.xlsx` builder |

## Quick Start

### 1. Install into a Project or Global OpenCode Config

Copy `.opencode/` and `standards/` into any repository (or copy `.opencode/{agents,commands,skills}` into `~/.config/opencode/` and set `STANDARDS_CHECKLIST_XLSX` if storing `standards/` centrally):

```sh
cp -R .opencode standards /path/to/your-repo/
```

Prerequisites for remote GitHub PR reviews:
- Python 3.9+ (runtime scripts use **Python stdlib only** — zero `pip` dependencies required at runtime)
- GitHub CLI (`gh auth login`) for remote PR fetching and review publishing (`--local` mode requires only `git`)

### 2. Run a Review in OpenCode

```text
/PR-review 42
/PR-review https://github.com/owner/repo/pull/42
/PR-review                  # reviews PR for current branch
/PR-review --local          # offline review of uncommitted local changes
/review-standards HEAD~1    # quick local read-only standards check
```

## Model Configuration

All 8 agents default to verified `$0` free models (`free` preset) using the battle-tested routing and cross-family review lineup:

| Role | Agents | Default Free Model |
|---|---|---|
| `lead` | `pr-review-lead` | `opencode/mimo-v2.6-flash-free` |
| `scout` | `pr-review-scout` | `opencode/mimo-v2.6-flash-free` |
| `merger` | `pr-standards-merger` | `opencode/mimo-v2.6-flash-free` |
| `fast_reviewer` | `pr-standards-reviewer-perf`, `pr-standards-reviewer-ref` | `opencode/nemotron-3.5-super-vl-free#low` |
| `reviewer` | `pr-standards-reviewer-func`, `standards-reviewer` | `opencode/nemotron-3.5-super-vl-free#medium` |
| `sec_reviewer` | `pr-standards-reviewer-sec` | `opencode/nemotron-3.5-super-vl-free#high` |

Switch presets or override individual roles anytime:

```sh
python3 .opencode/model_config.py status
python3 .opencode/model_config.py presets
python3 .opencode/model_config.py apply                        # default $0 Pool A (MiMo + Nemotron)
python3 .opencode/model_config.py rotate                       # instant $0 quota rotation (free -> free-muse -> free-gemma)
python3 .opencode/model_config.py apply --preset free-muse     # $0 Pool B (Flint + Hy4 + Muse Ember + Tidepool)
python3 .opencode/model_config.py apply --preset free-gemma    # $0 Pool C (Google Gemma 4 + Tidepool)
python3 .opencode/model_config.py apply --preset hybrid        # Paid Gemini + Free OpenCode mix
python3 .opencode/model_config.py apply --preset triad         # Copilot + Gemini + Free mix
python3 .opencode/model_config.py apply --preset inherit       # Inherit active session model
```

## Editing Engineering Standards

`standards/README.md` and `standards/01..04-*.md` are the source of truth. After editing any Markdown standard, regenerate `standards/standards-checklist.xlsx` (offline builder requires `openpyxl`):

```sh
python3 standards/build_checklist.py
```

## Verification & Tests

```sh
python3 -m unittest discover -s .opencode -p 'test_*.py'
python3 -m unittest discover -s .opencode/skills/pr-standards-review/scripts -p 'test_*.py'
python3 -m unittest discover -s standards -p 'test_*.py'
python3 .opencode/model_config.py status
```
