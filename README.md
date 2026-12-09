# project-memory

A cross-harness meta-skill built on the [Agent Skills (`agentskills.io`)](https://agentskills.io/specification) open standard.

Install `project-memory` once globally so any coding agent—**Antigravity / Gemini CLI**, **Claude Code**, **Hermes Agent**, **Codex**, **Cursor**, or **OpenCode**—can create, update, validate, and prune a repository's shared project skill at `.agents/skills/<project>/SKILL.md`.

## Why

- **Single source of truth:** Project invariants, code maps, verification commands, and pitfalls live inside the target repo and travel with git branches.
- **Coexistence & cross-check:** Builds continuously on existing project/domain skills without forcing removal—filling missing repo-wide detail and setting clear precedence when older skills conflict with disk.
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

For repos that also use **Claude Code**, expose the canonical project skill without duplicating files:

```bash
mkdir -p .claude/skills
ln -sfn ../../.agents/skills/<project-slug> .claude/skills/<project-slug>
```

## Triggering Updates in Target Projects

Skills are passive until invoked. Add this short rule to a target repo's `AGENTS.md` (and `CLAUDE.md` if used) so every harness knows when to maintain project memory:

```markdown
## Project Memory
After completing a milestone, architecture change, or repeated correction, use the `project-memory` skill to create, update, or prune `.agents/skills/<project-slug>/SKILL.md` and show `git diff` for review.
```

## Status Output

Every harness using `project-memory` reports a consistent status line before its diff and summary:

```text
Skill '<project-slug>' created! (.agents/skills/<project-slug>/SKILL.md)
Self-improvement review: Skill '<project-slug>' patched (.agents/skills/<project-slug>/SKILL.md)
Self-improvement review: Skill '<project-slug>' up to date (.agents/skills/<project-slug>/SKILL.md)
```

## Validation & Tests

```bash
python3 skills/project-memory/scripts/validate.py --strict-hermes skills/project-memory/SKILL.md
python3 -m unittest discover -s tests -v
bash -n install.sh
```

## License

[MIT](./LICENSE)
