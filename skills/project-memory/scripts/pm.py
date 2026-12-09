#!/usr/bin/env python3
"""Zero-dependency helper CLI for /project-memory status, wire, doctor, and update."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
SKILL_NAME = "project-memory"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _links import (  # noqa: E402
    create_dir_link,
    file_matches_source,
    is_dangling_link,
    is_link_or_junction,
    link_matches_target,
    read_link_target,
)
from validate import parse_frontmatter, validate_skill  # noqa: E402

OPENCODE_CMD_SRC = SKILL_DIR / "assets" / "opencode-command.md"

AGENTS_MD_SNIPPET = (
    "## Project Memory\n\n"
    "After solving a non-trivial workflow, integration, or repeated correction, "
    "use `/project-memory save` (or `/project-memory audit`) to update `.agents/skills/` "
    "and show the status banner and diff for review.\n"
)


def read_skill_version(skill_md: Path) -> str:
    if not skill_md.is_file():
        return "unknown"
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return "unknown"
    parts = text.split("---", 2)
    if len(parts) < 3:
        return "unknown"
    fields, _ = parse_frontmatter(parts[1])
    return fields.get("version", "unknown") or "unknown"


def discover_skills(repo: Path) -> tuple[list[Path], list[Path]]:
    skills_dir = repo / ".agents" / "skills"
    if not skills_dir.is_dir():
        return [], []
    skills = sorted(p for p in skills_dir.glob("*/SKILL.md") if p.is_file())
    flat_md = sorted(p for p in skills_dir.glob("*.md") if p.is_file())
    return skills, flat_md


def claude_link_state(repo: Path, slug: str, skill_dir: Path) -> str:
    dest = repo / ".claude" / "skills" / slug
    if is_link_or_junction(dest):
        if is_dangling_link(dest):
            return f"conflict (dangling link to {read_link_target(dest)})"
        if link_matches_target(dest, skill_dir):
            return "linked"
        return f"conflict (points to {read_link_target(dest)})"
    if dest.exists():
        return "conflict (not a link)"
    return "missing"


def gitignore_status(repo: Path) -> str:
    try:
        inside = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return "unknown (git not found)"
    if inside.returncode != 0:
        return "not-a-git-repo"
    chk = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", "-q", ".agents/skills"],
        capture_output=True,
        text=True,
        check=False,
    )
    if chk.returncode == 0:
        return "ignored (.agents/skills is gitignored)"
    if chk.returncode == 1:
        return "trackable"
    return "unknown"


def agents_md_has_trigger(repo: Path) -> bool:
    agents_md = repo / "AGENTS.md"
    if not agents_md.is_file():
        return False
    return SKILL_NAME in agents_md.read_text(encoding="utf-8", errors="replace")


def parse_hermes_trusted_dirs(config_text: str) -> list[Path]:
    """Extract skills.trusted_project_dirs entries from Hermes config.yaml using stdlib only."""
    paths: list[Path] = []
    lines = config_text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)trusted_project_dirs\s*:(.*)$", lines[i])
        if not m:
            i += 1
            continue
        base_indent = len(m.group(1))
        rest = re.sub(r"\s+#.*$", "", m.group(2)).strip()
        if rest.startswith("[") and rest.endswith("]"):
            inner = rest[1:-1].strip()
            if inner:
                for raw in inner.split(","):
                    cleaned = raw.strip().strip("\"'")
                    if cleaned:
                        paths.append(Path(os.path.expanduser(cleaned)).resolve())
            i += 1
            continue
        i += 1
        while i < len(lines):
            raw_line = lines[i]
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                i += 1
                continue
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            if indent <= base_indent and not stripped.startswith("-"):
                break
            if indent < base_indent:
                break
            item_m = re.match(r"^\s*-\s*(.+)$", raw_line)
            if item_m:
                val = re.sub(r"\s+#.*$", "", item_m.group(1)).strip().strip("\"'")
                if val:
                    paths.append(Path(os.path.expanduser(val)).resolve())
            else:
                break
            i += 1
    return paths


def parse_hermes_write_approval(config_text: str) -> bool:
    """Return True if skills.write_approval is truthy in Hermes config.yaml."""
    in_skills = False
    for raw_line in config_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent == 0:
            in_skills = bool(re.match(r"^skills\s*:", stripped))
            continue
        if in_skills:
            m = re.match(r"^write_approval\s*:\s*(.+)$", stripped)
            if m:
                val = re.sub(r"\s+#.*$", "", m.group(1)).strip().strip("\"'").lower()
                return val in ("true", "yes", "1")
    return False


def hermes_trust_status(repo: Path) -> str:
    home = Path.home()
    hermes_dir = home / ".hermes"
    hermes_bin = shutil.which("hermes")
    if hermes_bin is None and not hermes_dir.is_dir():
        return "n/a (hermes not installed)"
    config_file = hermes_dir / "config.yaml"
    if not config_file.is_file():
        return f"unknown (config.yaml not found; run: hermes skills trust {repo})"
    try:
        trusted = parse_hermes_trusted_dirs(config_file.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return f"unknown (config.yaml unreadable; run: hermes skills trust {repo})"
    if repo.resolve() in trusted:
        return "trusted"
    return f"missing (run: hermes skills trust {repo})"


def git_run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def detect_skill_git_root(skill_dir: Path) -> Path | None:
    try:
        res = git_run(skill_dir, "rev-parse", "--show-toplevel")
    except FileNotFoundError:
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    return Path(res.stdout.strip()).resolve()


def cmd_status(repo: Path) -> int:
    skills, flat_md = discover_skills(repo)
    failed = False

    print(f"Repo: {repo}")
    print(f"Git visibility: {gitignore_status(repo)}")
    print(f"AGENTS.md trigger: {'present' if agents_md_has_trigger(repo) else 'missing'}")
    print(f"Hermes trust: {hermes_trust_status(repo)}")

    for stray in flat_md:
        failed = True
        print(
            f"ERROR stray flat file: {stray.relative_to(repo)} (move to <skill-slug>/SKILL.md)",
            file=sys.stderr,
        )

    if not skills:
        print("Skills: none found in .agents/skills/ — run /project-memory init")
        return 1 if failed else 0

    print(f"Skills ({len(skills)}):")
    for skill_file in skills:
        skill_dir = skill_file.parent
        slug = skill_dir.name
        line_count = len(skill_file.read_text(encoding="utf-8", errors="replace").splitlines())
        errors, warnings = validate_skill(skill_file, strict_hermes=True)
        claude_state = claude_link_state(repo, slug, skill_dir)
        state = "ERROR" if errors else ("WARN" if warnings else "OK")
        print(f"  - {slug}: {state} ({line_count} lines, claude-link: {claude_state})")
        for w in warnings:
            print(f"      WARN  {w}", file=sys.stderr)
        for e in errors:
            print(f"      ERROR {e}", file=sys.stderr)
        if errors:
            failed = True

    return 1 if failed else 0


def cmd_wire(repo: Path, dry_run: bool, skip_claude: bool, skip_agents_md: bool, trust_hermes: bool) -> int:
    skills, _ = discover_skills(repo)
    status = 0

    if not skip_claude:
        if not skills:
            print("SKIP  [claude] no skills found in .agents/skills/")
        for skill_file in skills:
            skill_dir = skill_file.parent
            slug = skill_dir.name
            dest = repo / ".claude" / "skills" / slug
            rel_target = os.path.join("..", "..", ".agents", "skills", slug)
            state = claude_link_state(repo, slug, skill_dir)
            if state == "linked":
                print(f"OK    [claude] already linked: .claude/skills/{slug}")
            elif state.startswith("conflict"):
                print(f"ERROR [claude] .claude/skills/{slug}: {state} (refusing to overwrite)", file=sys.stderr)
                status = 1
            elif dry_run:
                print(f"[dry-run] link .claude/skills/{slug} -> {rel_target}")
            else:
                try:
                    mode = create_dir_link(dest, skill_dir, link_target_str=rel_target)
                except OSError as exc:
                    print(f"ERROR [claude] .claude/skills/{slug}: {exc}", file=sys.stderr)
                    status = 1
                else:
                    label = "COPIED (UNC fallback)" if mode == "copy" else f"LINKED ({mode})"
                    print(f"{label} [claude] .claude/skills/{slug} -> {rel_target}")

    if not skip_agents_md:
        agents_md = repo / "AGENTS.md"
        if agents_md_has_trigger(repo):
            print("OK    [AGENTS.md] project-memory trigger already present")
        elif dry_run:
            action = "append" if agents_md.is_file() else "create"
            print(f"[dry-run] {action} AGENTS.md with '## Project Memory' trigger")
        else:
            if agents_md.is_file():
                existing = agents_md.read_text(encoding="utf-8")
                sep = "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
                agents_md.write_text(existing + sep + AGENTS_MD_SNIPPET, encoding="utf-8")
                print("UPDATED [AGENTS.md] appended '## Project Memory' trigger")
            else:
                agents_md.write_text(AGENTS_MD_SNIPPET, encoding="utf-8")
                print("CREATED [AGENTS.md] with '## Project Memory' trigger")

    ht = hermes_trust_status(repo)
    if ht == "trusted":
        if trust_hermes:
            print("OK    [hermes] project already trusted")
    elif ht.startswith("n/a"):
        if trust_hermes:
            print("ERROR [hermes] hermes CLI not installed", file=sys.stderr)
            status = 1
    elif trust_hermes:
        if dry_run:
            print(f"[dry-run] hermes skills trust {repo}")
        elif shutil.which("hermes") is None:
            print("ERROR [hermes] hermes CLI not found in PATH", file=sys.stderr)
            status = 1
        else:
            res = subprocess.run(["hermes", "skills", "trust", str(repo)], capture_output=True, text=True, check=False)
            if res.returncode == 0:
                print(f"TRUSTED [hermes] {repo}")
            else:
                msg = (res.stderr or res.stdout).strip() or f"exit {res.returncode}"
                print(f"ERROR [hermes] hermes skills trust failed: {msg}", file=sys.stderr)
                status = 1
    else:
        print(f"NOTE  [hermes] project not trusted yet — run: hermes skills trust {repo} (or re-run wire with --trust-hermes)")

    gi = gitignore_status(repo)
    if gi.startswith("ignored"):
        print("NOTE  .agents/skills is gitignored; skills remain local-only unless un-ignored in .gitignore.")

    return status


def opencode_config_dir(home: Path) -> Path:
    override = os.environ.get("OPENCODE_CONFIG_DIR", "").strip()
    if override:
        return Path(os.path.expanduser(override))
    return home / ".config" / "opencode"


def cmd_doctor(repo: Path | None) -> int:
    fails = 0
    warns = 0

    def report(level: str, msg: str) -> None:
        nonlocal fails, warns
        if level == "FAIL":
            fails += 1
        elif level == "WARN":
            warns += 1
        print(f"[{level:4s}] {msg}")

    skill_md = SKILL_DIR / "SKILL.md"
    version = read_skill_version(skill_md)

    print("=== Runtime & Meta-Skill ===")
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 10):
        report("PASS", f"Python {py_ver}")
    else:
        report("FAIL", f"Python {py_ver} (< 3.10 unsupported)")

    if shutil.which("git"):
        report("PASS", "git available in PATH")
    else:
        report("WARN", "git not found in PATH (update & gitignore checks limited)")

    errs, ws = validate_skill(skill_md, strict_hermes=True)
    if errs:
        report("FAIL", f"Bundled SKILL.md invalid ({len(errs)} error(s)): {errs[0]}")
    elif ws:
        report("WARN", f"Bundled SKILL.md v{version} valid with {len(ws)} warning(s): {ws[0]}")
    else:
        report("PASS", f"Bundled SKILL.md v{version} passes --strict-hermes")

    git_root = detect_skill_git_root(SKILL_DIR)
    if git_root is not None:
        branch = git_run(git_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "detached"
        dirty = bool(git_run(git_root, "status", "--porcelain").stdout.strip())
        if dirty:
            report("WARN", f"Meta-skill git checkout on '{branch}' has uncommitted changes")
        else:
            report("PASS", f"Meta-skill git checkout clean on '{branch}'")
    else:
        report("INFO", "Meta-skill installed as standalone copy (non-git)")

    print("\n=== Global Harness Links ===")
    home = Path.home()
    oc_dir = opencode_config_dir(home)
    harness_paths = [
        ("antigravity", home / ".gemini" / "config" / "skills" / SKILL_NAME),
        ("claude", home / ".claude" / "skills" / SKILL_NAME),
        ("hermes", home / ".hermes" / "skills" / SKILL_NAME),
        ("opencode", oc_dir / "skills" / SKILL_NAME),
        ("agents", home / ".agents" / "skills" / SKILL_NAME),
    ]
    installed_any = False
    for label, dest in harness_paths:
        if is_dangling_link(dest):
            installed_any = True
            report("FAIL", f"[{label}] dangling link: {dest} -> {read_link_target(dest)}")
        elif is_link_or_junction(dest):
            installed_any = True
            if link_matches_target(dest, SKILL_DIR):
                report("PASS", f"[{label}] linked: {dest}")
            else:
                report("WARN", f"[{label}] links elsewhere: {dest} -> {read_link_target(dest)}")
        elif dest.is_dir():
            installed_any = True
            copied_ver = read_skill_version(dest / "SKILL.md")
            if copied_ver == version:
                report("PASS", f"[{label}] standalone copy (v{copied_ver}): {dest}")
            else:
                report("WARN", f"[{label}] stale copy (v{copied_ver} vs bundled v{version}): {dest}")
    if not installed_any:
        report("WARN", "No global harness installations found (run install.py or npx skills add)")

    hermes_dest = home / ".hermes" / "skills" / SKILL_NAME
    if is_link_or_junction(hermes_dest) or hermes_dest.is_dir():
        hermes_cfg = home / ".hermes" / "config.yaml"
        if hermes_cfg.is_file() and parse_hermes_write_approval(
            hermes_cfg.read_text(encoding="utf-8", errors="replace")
        ):
            report("PASS", "Hermes skills.write_approval is enabled")
        else:
            report(
                "WARN",
                "Hermes skills.write_approval is not enabled (set skills.write_approval: true in ~/.hermes/config.yaml to guard global skills)",
            )

    oc_cmd = oc_dir / "commands" / f"{SKILL_NAME}.md"
    oc_present = (
        bool(os.environ.get("OPENCODE_CONFIG_DIR", "").strip())
        or oc_dir.is_dir()
        or oc_cmd.is_symlink()
        or oc_cmd.exists()
        or shutil.which("opencode") is not None
    )
    if oc_present and OPENCODE_CMD_SRC.is_file():
        if is_dangling_link(oc_cmd):
            report("FAIL", f"[opencode] dangling slash command link: {oc_cmd} -> {read_link_target(oc_cmd)}")
        elif file_matches_source(oc_cmd, OPENCODE_CMD_SRC):
            report("PASS", f"[opencode] slash command installed: {oc_cmd}")
        elif oc_cmd.is_file():
            report(
                "WARN",
                f"[opencode] slash command differs from bundled asset (stale or customized): {oc_cmd}",
            )
        else:
            report(
                "WARN",
                f"[opencode] slash command missing at {oc_cmd} (run: python3 install.py --target opencode)",
            )

    if repo is not None:
        print(f"\n=== Target Repository ({repo}) ===")
        skills, flat_md = discover_skills(repo)
        for stray in flat_md:
            report("FAIL", f"Stray flat file: {stray.relative_to(repo)} (must use <skill-slug>/SKILL.md)")
        if not skills:
            report("INFO", "No skills in .agents/skills/ (run /project-memory init)")
        for sf in skills:
            slug = sf.parent.name
            s_errs, s_ws = validate_skill(sf, strict_hermes=True)
            if s_errs:
                report("FAIL", f"Skill '{slug}': {s_errs[0]}")
            elif s_ws:
                report("WARN", f"Skill '{slug}': {s_ws[0]}")
            else:
                report("PASS", f"Skill '{slug}' passes --strict-hermes")

            c_state = claude_link_state(repo, slug, sf.parent)
            if c_state == "linked":
                report("PASS", f"Claude link '.claude/skills/{slug}' healthy")
            elif c_state.startswith("conflict"):
                report("FAIL", f"Claude link '.claude/skills/{slug}': {c_state}")
            elif (repo / ".claude").is_dir():
                report("WARN", f"Claude link '.claude/skills/{slug}' missing (run /project-memory wire)")

        if agents_md_has_trigger(repo):
            report("PASS", "AGENTS.md contains project-memory trigger")
        else:
            report("WARN", "AGENTS.md missing project-memory trigger (run /project-memory wire)")

        ht = hermes_trust_status(repo)
        if ht == "trusted":
            report("PASS", "Hermes project trust enabled")
        elif ht.startswith("n/a"):
            report("INFO", f"Hermes trust: {ht}")
        else:
            report("WARN", f"Hermes trust: {ht}")

        report("INFO", f"Git visibility: {gitignore_status(repo)}")

    verdict = "UNHEALTHY" if fails else "HEALTHY"
    print(f"\nVerdict: {verdict} ({fails} error(s), {warns} warning(s)) — {SKILL_NAME} v{version}")
    return 1 if fails else 0


def cmd_update(check_only: bool, branch_override: str | None) -> int:
    skill_md = SKILL_DIR / "SKILL.md"
    old_ver = read_skill_version(skill_md)
    git_root = detect_skill_git_root(SKILL_DIR)

    if git_root is None:
        print(f"Installed {SKILL_NAME} v{old_ver} (standalone non-git copy at {SKILL_DIR}).")
        print("Upgrade using the method you installed with:")
        print("  - npx skills:   npx skills add Harsya1/project-memory")
        print("  - Hermes CLI:   hermes skills update")
        print("  - Git clone:    git -C <repo> pull --ff-only && python3 <repo>/install.py --copy")
        return 0

    branch = git_run(git_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "HEAD"
    fetch = git_run(git_root, "fetch", "--quiet")
    if fetch.returncode != 0:
        detail = (fetch.stderr or fetch.stdout).strip() or f"exit {fetch.returncode}"
        print(f"ERROR: git fetch failed: {detail}", file=sys.stderr)
        return 1

    if branch_override:
        upstream = f"origin/{branch_override}"
        verify_ref = git_run(git_root, "rev-parse", "--verify", upstream)
        if verify_ref.returncode != 0:
            print(f"ERROR: remote branch '{upstream}' not found.", file=sys.stderr)
            return 1
    else:
        up = git_run(git_root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        if up.returncode != 0 or not up.stdout.strip():
            print("ERROR: current branch has no upstream tracking ref (pass --branch v1).", file=sys.stderr)
            return 1
        upstream = up.stdout.strip()

    behind = int(git_run(git_root, "rev-list", "--count", f"HEAD..{upstream}").stdout.strip() or "0")
    ahead = int(git_run(git_root, "rev-list", "--count", f"{upstream}..HEAD").stdout.strip() or "0")
    dirty = bool(git_run(git_root, "status", "--porcelain").stdout.strip())

    if check_only:
        if behind == 0:
            extra = f", {ahead} ahead" if ahead else ""
            dirty_note = ", uncommitted changes present" if dirty else ""
            print(f"Up to date: {SKILL_NAME} v{old_ver} (branch '{branch}', upstream '{upstream}'{extra}{dirty_note}).")
        else:
            print(
                f"Update available: {behind} commit(s) behind '{upstream}' (installed {SKILL_NAME} v{old_ver} on '{branch}')."
            )
            print("Run without --check to apply fast-forward update.")
        return 0

    if dirty:
        print("ERROR: working tree has uncommitted changes — commit or stash before updating.", file=sys.stderr)
        return 1

    if behind == 0:
        print(f"Already up to date: {SKILL_NAME} v{old_ver} (branch '{branch}').")
        return 0

    merge = git_run(git_root, "merge", "--ff-only", upstream)
    if merge.returncode != 0:
        detail = (merge.stderr or merge.stdout).strip() or f"exit {merge.returncode}"
        print(f"ERROR: fast-forward update failed: {detail}", file=sys.stderr)
        return 1

    new_ver = read_skill_version(skill_md)
    errs, _ = validate_skill(skill_md, strict_hermes=True)
    if errs:
        print(f"ERROR: updated SKILL.md failed validation: {errs[0]}", file=sys.stderr)
        return 1

    ver_transition = f"v{old_ver} -> v{new_ver}" if new_ver != old_ver else f"v{new_ver}"
    print(f"Updated {SKILL_NAME}: {ver_transition} ({behind} commit(s) applied from '{upstream}').")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Helper CLI for /project-memory status, wire, doctor, and update.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="List and validate in-repo skills and wiring status.")
    p_status.add_argument("repo", nargs="?", default=".", help="Target repository path (default: current dir).")

    p_wire = sub.add_parser("wire", help="Safely wire .claude/skills links and AGENTS.md trigger.")
    p_wire.add_argument("repo", nargs="?", default=".", help="Target repository path (default: current dir).")
    p_wire.add_argument("--dry-run", action="store_true", help="Preview changes without modifying disk.")
    p_wire.add_argument("--skip-claude", action="store_true", help="Skip creating .claude/skills links.")
    p_wire.add_argument("--skip-agents-md", action="store_true", help="Skip creating/updating AGENTS.md.")
    p_wire.add_argument("--trust-hermes", action="store_true", help="Explicitly run 'hermes skills trust <repo>'.")

    p_doctor = sub.add_parser("doctor", help="Run HEALTHY/UNHEALTHY diagnostics on runtime, global links, and repo.")
    p_doctor.add_argument("repo", nargs="?", default=None, help="Optional target repository path to inspect.")

    p_update = sub.add_parser("update", help="Check for or apply fast-forward updates to project-memory.")
    p_update.add_argument("--check", action="store_true", help="Check for updates without modifying disk.")
    p_update.add_argument("--branch", default=None, help="Compare/update against origin/<branch> instead of upstream.")

    args = parser.parse_args(argv)

    if args.command == "update":
        return cmd_update(check_only=args.check, branch_override=args.branch)

    if args.command == "doctor":
        target_repo: Path | None = None
        if args.repo is not None:
            target_repo = Path(args.repo).resolve()
            if not target_repo.is_dir():
                print(f"ERROR: directory not found: {target_repo}", file=sys.stderr)
                return 1
        elif (Path.cwd() / ".agents" / "skills").is_dir():
            target_repo = Path.cwd().resolve()
        return cmd_doctor(target_repo)

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"ERROR: directory not found: {repo}", file=sys.stderr)
        return 1

    if args.command == "status":
        return cmd_status(repo)
    return cmd_wire(
        repo,
        dry_run=args.dry_run,
        skip_claude=args.skip_claude,
        skip_agents_md=args.skip_agents_md,
        trust_hermes=args.trust_hermes,
    )


if __name__ == "__main__":
    raise SystemExit(main())
