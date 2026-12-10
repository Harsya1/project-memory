# Changelog

All notable changes to `project-memory` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [1.1.2] - 2026-12-10

### Added
- Deterministic drift detection (`pm.py drift`, `--mark`, `--ci`, `--fail-on-drift`, `--json`) via new stdlib module `skills/project-memory/scripts/_drift.py`: live per-file hash delta tracking in worktree-safe `<git-common-dir>/project-memory-state.json` (excluding `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` and pre-existing untouched untracked files), smart suppression when `.agents/skills/` is already updated, and Git-history CI baseline (`git log -1 -- .agents/skills/`) with graceful exit on untracked skills.
- Multi-harness fail-open lifecycle hook adapter (`pm.py hook --harness auto|antigravity|claude|hermes`) with stdin dialect sniffing, `stop_hook_active` / `continuationActive` / `executionNum` / `terminationReason` loop guards plus harness-independent mark-on-nudge outside the sandbox, and a 2-second internal time budget.
- Opt-in non-destructive hook wiring (`pm.py wire --hooks [antigravity,claude]`) with `--dry-run` preview, initial drift baseline seeding, atomic tmp+replace JSON writes, duplicate detection, and strict refusal on unparseable JSON, plus Hermes `cron add --workdir` & `pre_verify` guidance.
- Cross-OS Hermes home resolution (`HERMES_HOME` env override, `%LOCALAPPDATA%\hermes` on Windows, `~/.hermes` on Linux/macOS) in shared `_links.py`, `install.py`, and `pm.py`, plus legacy Windows `~/.hermes` migration warnings in `pm.py doctor`.
- Stdlib filesystem detection across Linux (`/proc/mounts`), macOS (`mount`), and Windows (`GetVolumeInformationW` / UNC) with automatic portable copy-sync fallback on non-POSIX/cross-OS filesystems (`ntfs`, `ntfs3`, `fuseblk`, `drvfs`, `9p`, `exfat`, `vfat`, `fat32`, `unc`).
- `pm.py wire --copy` portable mirror mode for dual-boot shared NTFS repositories, managed copy sync/stale detection (`synced (copy)` / `stale`), Git `core.symlinks=false` text-stub detection and recovery, exact `SKILL.md` casing checks, `.git` requirement warnings for Hermes, and Git `dubious ownership` diagnostics.
- Dual-Boot & Shared Partitions and Deterministic Automation guides in `README.md`, plus `pm.py drift --mark` integration in `SKILL.md` Step 5.

### Changed
- Upgraded `AGENTS.md` trigger snippet in `pm.py` and `README.md` from a passive reminder to an imperative conditional Definition-of-Done (`>=2` source files or non-trivial workflows).
- Separated meta-repo vs target-repo `.gitignore` visibility messaging in `pm.py status` and `pm.py wire`.

### Fixed
- Windows YAML double-quoted escaped backslash decoding (`"D:\\path\\repo"`) and case-insensitive path matching in `parse_hermes_trusted_dirs()`.
- Line-ending (`CRLF`/`LF`) normalization in `file_matches_source()` and `dir_matches_source()` to prevent false-positive stale warnings across Windows and Linux/macOS, plus idempotent updates for copied `project-memory` installs in `install.py`.

## [1.1.1] - 2026-12-09

### Added
- First-class OpenCode `/` slash command support via `skills/project-memory/assets/opencode-command.md` (`$ARGUMENTS` forwarder with zero duplicated instructions).
- `opencode` target in `install.py` (respecting `OPENCODE_CONFIG_DIR` or `~/.config/opencode/`) installing both `skills/project-memory` and `commands/project-memory.md`, plus safe uninstall preserving customized command files.
- Single-file cross-OS link helpers (`create_file_link_or_copy`, `file_matches_source`) in `skills/project-memory/scripts/_links.py`.
- OpenCode skill and slash-command health checks in `pm.py doctor`, plus WSL-to-Windows OpenCode setup instructions in `README.md`.

## [1.1.0] - 2026-12-09

### Added
- Cross-OS machine-level installer `install.py` (POSIX symlinks, Windows NTFS Directory Junctions without Admin/Developer Mode, `--copy` fallback, `--version`, `--force` for copied uninstall).
- Shared link module `skills/project-memory/scripts/_links.py` used by both `install.py` and `pm.py` (including Python 3.10–3.14 junction detection, UNC copy fallback, and safe link removal).
- `/project-memory doctor` (`pm.py doctor`) reporting `[PASS]`/`[WARN]`/`[FAIL]` and `Verdict: HEALTHY` or `UNHEALTHY` across runtime, global harness links, Hermes `skills.write_approval`, and target repo skills.
- `/project-memory update` (`pm.py update [--check] [--branch NAME]`) supporting fast-forward git updates (`v<old> -> v<new>`, dirty-tree refusal) and upgrade hints for standalone installs.
- 3-OS GitHub Actions CI matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`) targeting default branch `v1`, `main`, and `sandbox`.

### Changed
- Converted `install.sh` into a thin POSIX wrapper calling `install.py` with a macOS Xcode CLT Python stub check.
- Updated `README.md` with 1-line `npx skills add Harsya1/project-memory`, 3-OS git install, installer-vs-wire boundary, and `v1` default branch docs.

## [1.0.3] - 2026-12-09

### Added
- Stripped-placeholder error checks in `validate.py` (empty path segments `//`, isolated empty backticks, empty `Skill ''` banners) plus 3 advisory Hermes parity warnings (`oversized-body`, `references-sprawl`, `incident-log-shape`).
- Hermes project trust detection (`skills.trusted_project_dirs`) in `pm.py status` and safe opt-in `--trust-hermes` in `pm.py wire`.
- `author` and `metadata.hermes.{category, tags}` frontmatter in `SKILL.md`, explicit `<skill-dir>` / `${HERMES_SKILL_DIR}` script resolution, and Hermes write-protection docs.

### Changed
- **Breaking (banner prefix):** Renamed status banner prefix from `Self-improvement review:` to `project-memory:` to avoid colliding with Hermes's native background review.

## [1.0.2] - 2026-12-09

### Added
- Slash command router in `SKILL.md` (`argument-hint`) supporting `/project-memory init`, `save`, `audit`, `status`, and `wire`.
- On-demand `references/init-playbook.md` for bootstrapping a repository's initial goals, feature architecture, and build reference.
- Bundled zero-dependency helper CLI `skills/project-memory/scripts/pm.py` for deterministic `status` and `wire`.

## [1.0.1] - 2026-12-09

### Added
- Primary playbook template `references/workflow-skill-template.md` for Hermes-style topic-scoped procedural skills (e.g. `api-be-fe-integration`, `bff-api-development`).
- Flat-`.md` filename rejection in `validate.py` enforcing `<skill-slug>/SKILL.md`.

### Changed
- Shifted default target from a single repo wiki note to specific procedural workflow skills, keeping `<repo-slug>/SKILL.md` as an optional cross-cutting baseline and allowing global `~/.agents/skills/` only on explicit user request.

## [1.0.0] - 2026-12-09

### Added
- Initial cross-harness `project-memory` skill (`agentskills.io` + Hermes ≤60-char description), `project-skill-template.md`, zero-dependency `validate.py`, `install.sh`, unit tests, and GitHub Actions CI.
- Continuity & cross-check precedence rules (`## Related Skills`), `.gitignore` awareness, and anti-drift rules against transient breakages and commit hashes.
