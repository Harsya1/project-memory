---
name: project-memory
description: Use when capturing or updating project memory in SKILL.md.
license: MIT
platforms: [linux, macos, windows]
---

# Project Memory

Maintain a repository's shared project skill at `.agents/skills/<project-slug>/SKILL.md` (with optional `references/*.md`) as the verified source of truth across all AI coding harnesses.
Every claim written must match the current repository on disk; updates build continuously on existing project/domain skills while replacing and pruning stale rules instead of accumulating changelog sediment.

## When to Use

- Bootstrapping project memory after initial setup or several foundational tasks
- Capturing recurring architectural invariants, domain rules, or non-obvious code boundaries
- Recording verified build, test, typecheck, or runtime gotchas that caused real failures
- Persisting repeated user corrections so future sessions and other harnesses do not repeat them
- Pruning or updating an existing project skill after a refactor, migration, or milestone

**Do NOT use for:**
- One-off fixes or temporary workarounds that will not recur
- Generic language, framework, or library knowledge the agent already knows
- Unverified assumptions from chat history that were not checked against the repo
- Transient broken commits, unfixed regressions at HEAD, or commit hashes (report them directly to the user instead)
- Chronological session diaries, task logs, or "Phase X DONE" progress snapshots

## Canonical Layout & Cross-Harness Wiring

```text
<target-repo>/
└── .agents/
    └── skills/
        └── <project-slug>/
            ├── SKILL.md          # Required: concise current truth (target <= 200 lines)
            └── references/       # Optional: deep specs, API matrices, or long guides
```

- **Naming:** `<project-slug>` must match frontmatter `name` (`a-z`, `0-9`, `-`, max 64 chars). Use one canonical skill per repo unless distinct sub-domains truly need separate skills.
- **Native discovery:** Antigravity, Gemini CLI, Hermes Agent, Codex, Cursor, and OpenCode discover `.agents/skills/*/SKILL.md` directly.
- **Claude Code bridge (optional, only if repo uses Claude Code):** expose the same skill via relative symlink instead of copying files:
  ```bash
  mkdir -p .claude/skills && ln -sfn ../../.agents/skills/<project-slug> .claude/skills/<project-slug>
  ```
- **Trigger reminder (optional):** add a 2-line section in the repo's `AGENTS.md` (and `CLAUDE.md` if present) instructing agents to run `project-memory` after major milestones or repeated corrections.

## Procedure

### 1. Survey Existing Memory
Search `.agents/skills/`, `.claude/skills/`, `AGENTS.md`, and any active companion or legacy global skills for this repo.
- If `.agents/skills/<project-slug>/SKILL.md` already exists, extend and prune it in place. Never create versioned sibling copies (`-v2`, `-v3`).
- If other project or domain skills already exist (in-repo or global), read them first without deleting or forcing removal. Note what they already cover accurately, what gaps need deeper repo-level detail, and where older claims conflict with current code.
- Check git visibility (`git check-ignore -q .agents/skills/<project-slug>/SKILL.md`). If gitignored, flag it to the user so they can decide between local-only memory or un-ignoring `.agents/skills/`.
- Completion criterion: target path `<repo>/.agents/skills/<project-slug>/SKILL.md`, gitignore status, and existing companion/legacy skill coverage checked.

### 2. Verify Facts Against Disk
Inspect current repository files, config, scripts, and recent git history for every candidate fact.
- Verify every file path, directory name, route, env var, symbol, and shell command directly on disk.
- Discard anything inferred purely from conversation memory that cannot be confirmed in the current tree.
- Completion criterion: every path, command, and invariant to be written has been checked against current files.

### 3. Write, Replace, and Prune
- **New skill:** start from [project-skill-template.md](./references/project-skill-template.md).
- **Existing skill:** audit every existing section against current code first. Replace outdated wording and delete obsolete rules before adding new ones.
- **Continuity & cross-check:** when companion or legacy skills exist for the repo, do not duplicate their accurate specialist rules verbatim. Focus on missing gaps, sharper repo-wide invariants, and deeper verified details, then list them under `## Related Skills` (backticked names for global skills, relative links for in-repo siblings) with the precedence rule: agents may continue using existing skills and cross-check here, and when an older skill conflicts with current code on disk, this verified `SKILL.md` wins.
- **Frontmatter rules:**
  - `name` matches `<project-slug>`.
  - `description` starts with `Use when`, states triggering context only (never summarizes workflow), ends with a period, and stays **<= 60 characters** so Hermes Agent does not clip or reject it.
- **Size discipline:** keep `SKILL.md` <= 200 lines. Move bulky specs, schema tables, or deep debugging guides into `references/<topic>.md` and link them with relative paths (`./references/<topic>.md`).
- Completion criterion: `SKILL.md` contains only current, verified, durable project truth.

### 4. Validate
Run the bundled validator [validate.py](./scripts/validate.py) through Python explicitly (never rely on executable bits):

```bash
python3 <path-to-project-memory>/scripts/validate.py --strict-hermes .agents/skills/<project-slug>/SKILL.md
```

Fix every reported error and warning until exit code is `0`.
- Completion criterion: validator exits `0` with zero errors.

### 5. Emit Status Banner and Present Diff
Start the memory update report with the exact status line matching what happened:
- Created new skill: `Skill '<project-slug>' created! (<path>)`
- Updated or pruned existing skill: `Self-improvement review: Skill '<project-slug>' patched (<path>)`
- Audited against disk with no changes needed: `Self-improvement review: Skill '<project-slug>' up to date (<path>)`

Follow the banner with `git diff` and a brief **Added / Updated / Pruned** summary. When the skill is untracked or gitignored (`git diff` is empty), show the exact changed or created lines directly and state its gitignored/untracked status.
- Do NOT auto-commit or push unless the user explicitly asks.
- Note that most harnesses load skill indexes at session start, so a newly created skill appears in the next fresh session.
- Completion criterion: exact status banner emitted and user has a visible diff/summary to approve, even when `.agents/` is gitignored.

## Anti-Drift Invariants

- **No machine-local paths:** never write user home directories, OS drive letters, or WSL UNC paths; use repo-relative paths only.
- **No silent duplication:** one rule lives in one place; do not copy `AGENTS.md` rules verbatim into `SKILL.md` or vice versa.
- **No ephemeral status prose:** state what the codebase IS today, not historical sprint progress.
- **No transient breakages or commit hashes:** report fresh regressions or compile errors in your reply; only record durable structural traps (and prune known baseline issues once fixed).
- **No unverified edits:** if a command or file path was not checked in the repo, leave it out.

## Verification

- [ ] Target lives at `.agents/skills/<project-slug>/SKILL.md` (no `-v2`/`-v3` siblings)
- [ ] `description` starts with `Use when`, ends with `.`, and is <= 60 characters
- [ ] Every referenced file path, command, and relative link exists in the repo
- [ ] `validate.py --strict-hermes` exits `0`
- [ ] Companion/legacy skills (if any) cross-referenced in `## Related Skills` with precedence rule instead of duplicated
- [ ] Exact status banner (`created!`, `patched`, or `up to date`) plus diff and Added/Updated/Pruned summary presented to the user
