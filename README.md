# project-memory

A cross-harness meta-skill built on the [Agent Skills (`agentskills.io`)](https://agentskills.io/specification) open standard.

Install `project-memory` once globally so any coding agent—**Antigravity / Gemini CLI**, **Claude Code**, **Hermes Agent**, **Codex**, **Cursor**, or **OpenCode**—can organically extract, update, validate, and prune **actionable procedural skills** inside a repository (default: `.agents/skills/<topic-slug>/SKILL.md`, e.g. `api-be-fe-integration` or `bff-api-development`, plus an optional cross-cutting repo baseline).

## Why

- **Procedural playbooks, not passive notes:** Captures concrete workflow steps, wrong-vs-right code snippets, pitfalls, and verification checks after real tasks—so harnesses load only the topic skill needed for the current job.
- **Coexistence & cross-check:** Builds continuously on existing project/domain skills without forcing removal—filling missing details and setting clear precedence when older skills conflict with disk.
- **Anti-drift by default:** Updates replace stale rules and prune obsolete items instead of appending session logs or creating `-v2` / `-v3` copies.
- **Zero dependencies:** Pure Markdown + a Python 3 stdlib validator + a minimal symlink installer.

## Quick Start

```bash
git clone https://github.com/Harsya1/project-memory.git
cd project-memory
./install.sh --dry-run   # preview detected harnesses
./install.sh             # symlink into detected harnesses + ~/.agents/skills
```

To target specific harnesses or uninstall later:

```bash
./install.sh --target antigravity,claude,hermes,agents
./install.sh --all
./install.sh --uninstall
```

## Harness Discovery Matrix

| Harness | Global Skill Path | In-Repo Project Skill Path |
| :--- | :--- | :--- |
| **Antigravity / Gemini CLI** | `~/.gemini/config/skills/` | `.agents/skills/` |
| **Hermes Agent** | `~/.hermes/skills/` | `.agents/skills/` |
| **Codex / Cursor / OpenCode** | `~/.agents/skills/` | `.agents/skills/` |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` *(symlink to `.agents/skills/`)* |

For repos that also use **Claude Code**, expose each skill without duplicating files:

```bash
mkdir -p .claude/skills
ln -sfn ../../.agents/skills/<skill-slug> .claude/skills/<skill-slug>
```

## Commands

Invoke directly as `/project-memory <subcommand>` in Antigravity, Claude Code, Hermes, OpenCode, or Cursor (`$project-memory` in Codex):

| Command | Purpose |
| :--- | :--- |
| `/project-memory init` | Read README, architecture docs, PRDs, per-feature technical specs, manifests, and goals to create `.agents/skills/<repo-slug>/SKILL.md` as the initial build reference and propose 1–3 candidate topic skills. |
| `/project-memory save [topic]` *(default)* | Extract or patch a procedural workflow skill at `.agents/skills/<topic-slug>/SKILL.md` (or `~/.agents/skills/<topic-slug>/SKILL.md` on explicit global request). |
| `/project-memory audit [skill]` | Verify all `.agents/skills/*/SKILL.md` (or a named skill) against disk, fix drift, and prune fixed pitfalls. |
| `/project-memory status` | Read-only inventory, line counts, strict validation, `.claude/skills` symlinks, `AGENTS.md` trigger, and `.gitignore` check (`scripts/pm.py status`). |
| `/project-memory wire` | Safely create relative `.claude/skills/<slug>` symlinks and append the `AGENTS.md` trigger snippet (`scripts/pm.py wire`). |

## Topic Skills vs Repo Baseline

Every skill uses the standard `<skill-slug>/SKILL.md` folder layout (never flat `.md` files) so all harnesses auto-discover it:

- **Topic / workflow skill (default):** `.agents/skills/api-be-fe-integration/SKILL.md`, `.agents/skills/bff-api-development/SKILL.md` — actionable playbook created or patched after non-trivial work (`references/workflow-skill-template.md`).
- **Repo baseline (optional):** `.agents/skills/<repo-slug>/SKILL.md` — slim cross-cutting invariants and commands (`references/project-skill-template.md`).
- **Cross-project global skill (explicit opt-in only):** `~/.agents/skills/<topic-slug>/SKILL.md` when you explicitly want a workflow reused across multiple repos.

## Triggering Updates in Target Projects

Skills are passive until invoked. Add this short rule to a target repo's `AGENTS.md` (and `CLAUDE.md` if used) so every harness knows when to extract or refine skills:

```markdown
## Project Memory
After solving a non-trivial workflow, integration, or repeated correction, use the `project-memory` skill to create, patch, or prune the relevant `.agents/skills/<topic-slug>/SKILL.md` (or repo baseline) and show the status banner and diff for review.
```

## Status Output

Every harness using `project-memory` reports a consistent status line before its diff and summary:

```text
Skill '<skill-slug>' created! (.agents/skills/<skill-slug>/SKILL.md)
Self-improvement review: Skill '<skill-slug>' patched (.agents/skills/<skill-slug>/SKILL.md)
Self-improvement review: Skill '<skill-slug>' up to date (.agents/skills/<skill-slug>/SKILL.md)
```

## Validation & Tests

```bash
python3 skills/project-memory/scripts/validate.py --strict-hermes skills/project-memory/SKILL.md
python3 skills/project-memory/scripts/pm.py status /path/to/target-repo
python3 skills/project-memory/scripts/pm.py wire /path/to/target-repo --dry-run
python3 -m unittest discover -s tests -v
bash -n install.sh
```

## License

[MIT](./LICENSE)
