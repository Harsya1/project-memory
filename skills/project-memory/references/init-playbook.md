# `/project-memory init` Playbook

Use this playbook only when bootstrapping or refreshing a repository's initial build reference and project memory baseline at `.agents/skills/<repo-slug>/SKILL.md`.

## 1. Document Discovery Order

Start with a **single batched discovery scan** instead of serially reading 15–25 files:
```bash
python3 <skill-dir>/scripts/fast.py init-scan
```
Use the `<= 8 KB` structured digest (`ROOT MAP`, `OVERVIEW`, `MANIFESTS`, `DOCS & SPECS`, `EXISTING SKILLS`, `OMITTED`) to pick **2–5 high-signal files** for targeted reads before writing a single line, prioritizing:
1. **Overview & agent rules:** `README.md`, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`.
2. **Build & runtime manifests:** `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `Makefile`, `Dockerfile*`, `docker-compose*.yml`, `.env.example`, `.github/workflows/*.yml`.
3. **Goals, architecture & PRDs:** `ARCHITECTURE.md`, `SPEC.md`, `PRD*.md`, `docs/**`, `.requirement/**`, `adr/**`.
4. **Per-feature technical specs & contracts:** OpenAPI/Swagger specs, GraphQL/DB schemas (`schema.prisma`, `*.sql`, `migrations/`), feature design docs.
5. **Existing skills:** `.agents/skills/*/SKILL.md`, `.claude/skills/`, and any companion or legacy global skills covering this repo.

## 2. Docs-vs-Code Conflict Rule

PRDs and architecture docs frequently lag behind implementation.
- Cross-check every folder boundary, route, API contract, env var, and build/test command against actual files on disk.
- Write **verified current truth** into `SKILL.md`; if a spec or PRD conflicts with the current codebase, flag the discrepancy directly to the user in your summary rather than copying stale doc claims.

## 3. Synthesize the Initial Build Reference

- Target: `.agents/skills/<repo-slug>/SKILL.md` (extend and prune in place if it already exists).
- Start from [project-skill-template.md](./project-skill-template.md).
- Include:
  - **Project Goals & Feature Architecture:** core product goal, hard scope boundaries, and technical approach per major feature area.
  - **Code Map:** only non-obvious directories, entry points, and module ownership boundaries.
  - **Invariants:** cross-cutting auth, data-contract, security, and UI/domain rules.
  - **Commands & Verification:** exact verified install, dev, test, typecheck, lint, and build commands.
  - **Pitfalls & Related Skills:** active baseline traps and cross-check references to companion/legacy skills without duplicating them.
- Keep `SKILL.md` <= 200 lines. Offload dense per-feature specs, endpoint matrices, or schema references into `.agents/skills/<repo-slug>/references/<feature>.md` and link them with relative paths.

## 4. Propose Candidate Topic Skills (Anti-Spam)

Do **not** blindly generate dozens of thin skill files during `init`.
- Identify **1–3 high-value candidate topic skills** from the repo's feature specs or recurring workflows (e.g., `api-be-fe-integration`, `bff-api-development`, `auth-session-flow`).
- List those candidates in your reply so the user can choose which ones to generate via `/project-memory save <topic>`.

## 5. Validate, Check Wiring, and Report

Resolve `<skill-dir>` as the directory containing `project-memory`'s `SKILL.md` (in Hermes: `${HERMES_SKILL_DIR}`).

1. Run `python3 <skill-dir>/scripts/validate.py --strict-hermes .agents/skills/<repo-slug>/SKILL.md` until exit `0`.
2. Run `python3 <skill-dir>/scripts/fast.py index` to create/refresh `.agents/INDEX.md`.
3. Run `python3 <skill-dir>/scripts/pm.py status` to report gitignore visibility, `.agents/INDEX.md` freshness, `.claude/skills/` symlink status, Hermes project trust, and `AGENTS.md` trigger status (suggest `/project-memory wire` if unwired).
4. Emit `project-memory: Skill '<repo-slug>' created! (.agents/skills/<repo-slug>/SKILL.md)` (or `project-memory: Skill '<repo-slug>' patched (...)` if refreshing an existing baseline), followed by the diff/summary and candidate topic skills. Never auto-commit.
