#!/usr/bin/env python3
"""Zero-dependency helper CLI for /project-memory status and wire commands."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate import validate_skill  # noqa: E402

AGENTS_MD_SNIPPET = (
    "## Project Memory\n\n"
    "After solving a non-trivial workflow, integration, or repeated correction, "
    "use `/project-memory save` (or `/project-memory audit`) to update `.agents/skills/` "
    "and show the status banner and diff for review.\n"
)


def discover_skills(repo: Path) -> tuple[list[Path], list[Path]]:
    skills_dir = repo / ".agents" / "skills"
    if not skills_dir.is_dir():
        return [], []
    skills = sorted(p for p in skills_dir.glob("*/SKILL.md") if p.is_file())
    flat_md = sorted(p for p in skills_dir.glob("*.md") if p.is_file())
    return skills, flat_md


def claude_link_state(repo: Path, slug: str, skill_dir: Path) -> str:
    dest = repo / ".claude" / "skills" / slug
    if dest.is_symlink():
        raw = os.readlink(dest)
        resolved = (dest.parent / raw).resolve()
        return "linked" if resolved == skill_dir.resolve() else f"conflict (points to {raw})"
    if dest.exists():
        return "conflict (not a symlink)"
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
    return "project-memory" in agents_md.read_text(encoding="utf-8", errors="replace")


def cmd_status(repo: Path) -> int:
    skills, flat_md = discover_skills(repo)
    failed = False

    print(f"Repo: {repo}")
    print(f"Git visibility: {gitignore_status(repo)}")
    print(f"AGENTS.md trigger: {'present' if agents_md_has_trigger(repo) else 'missing'}")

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


def cmd_wire(repo: Path, dry_run: bool, skip_claude: bool, skip_agents_md: bool) -> int:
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
                print(f"[dry-run] mkdir -p .claude/skills && ln -s {rel_target} .claude/skills/{slug}")
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(rel_target, dest)
                print(f"LINKED [claude] .claude/skills/{slug} -> {rel_target}")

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

    gi = gitignore_status(repo)
    if gi.startswith("ignored"):
        print("NOTE  .agents/skills is gitignored; skills remain local-only unless un-ignored in .gitignore.")

    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Helper CLI for /project-memory status and wire.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="List and validate in-repo skills and wiring status.")
    p_status.add_argument("repo", nargs="?", default=".", help="Target repository path (default: current dir).")

    p_wire = sub.add_parser("wire", help="Safely wire .claude/skills symlinks and AGENTS.md trigger.")
    p_wire.add_argument("repo", nargs="?", default=".", help="Target repository path (default: current dir).")
    p_wire.add_argument("--dry-run", action="store_true", help="Preview changes without modifying disk.")
    p_wire.add_argument("--skip-claude", action="store_true", help="Skip creating .claude/skills symlinks.")
    p_wire.add_argument("--skip-agents-md", action="store_true", help="Skip creating/updating AGENTS.md.")

    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"ERROR: directory not found: {repo}", file=sys.stderr)
        return 1

    if args.command == "status":
        return cmd_status(repo)
    return cmd_wire(repo, dry_run=args.dry_run, skip_claude=args.skip_claude, skip_agents_md=args.skip_agents_md)


if __name__ == "__main__":
    raise SystemExit(main())
