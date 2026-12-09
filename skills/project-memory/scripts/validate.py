#!/usr/bin/env python3
"""Zero-dependency validator for agentskills.io and Hermes-compatible SKILL.md files."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TOP_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(.*)$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LOCAL_PATH_PATTERNS = (
    re.compile(r"(?<![\w.-])/(?:home|Users)/[^\s`\"')>]+"),
    re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:\\[^\s`\"')>]+"),
    re.compile(r"\\\\wsl(?:\.localhost|\$)\\[^\s`\"')>]+"),
)

MAX_NAME_CHARS = 64
MAX_DESC_CHARS = 1024
HERMES_DESC_CHARS = 60
MAX_RECOMMENDED_BODY_LINES = 200


def unquote_yaml_scalar(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def parse_frontmatter(block: str) -> dict[str, str]:
    """Parse top-level scalar fields from YAML frontmatter using stdlib only."""
    fields: dict[str, str] = {}
    lines = block.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        match = TOP_KEY_RE.match(line)
        if not match:
            i += 1
            continue
        key, rest = match.group(1), match.group(2).strip()
        if rest in (">", ">-", ">+", "|", "|-", "|+"):
            is_folded = rest.startswith(">")
            i += 1
            block_lines: list[str] = []
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block_lines.append(lines[i].strip())
                i += 1
            joined = " ".join(p for p in block_lines if p) if is_folded else "\n".join(block_lines).strip()
            fields[key] = joined
            continue
        fields[key] = unquote_yaml_scalar(rest)
        i += 1
    return fields


def strip_fenced_blocks(text: str) -> str:
    kept: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue
        if not in_fence:
            kept.append(line)
    return "\n".join(kept)


def validate_skill(path: Path, strict_hermes: bool = False) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    skill_file = path / "SKILL.md" if path.is_dir() else path
    if not skill_file.is_file():
        return [f"File not found: {skill_file}"], warnings

    try:
        content = skill_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"Failed to read UTF-8 file: {exc}"], warnings

    if not re.match(r"^---\r?\n", content):
        return ["Frontmatter must start at byte 0 with '---' (no leading whitespace or BOM)."], warnings

    close_match = re.search(r"\r?\n---(?:\r?\n|$)", content[3:])
    if not close_match:
        return ["Frontmatter is missing closing '---' delimiter."], warnings

    fm_raw = content[3 : 3 + close_match.start()].lstrip("\r\n")
    body = content[3 + close_match.end() :]
    fields = parse_frontmatter(fm_raw)

    name = fields.get("name", "")
    if not name:
        errors.append("Missing required frontmatter field: 'name'.")
    else:
        if len(name) > MAX_NAME_CHARS or not NAME_RE.match(name):
            errors.append(
                f"Invalid 'name' ({name!r}): must match lowercase letters, digits, hyphens and be <= {MAX_NAME_CHARS} chars."
            )
        parent_name = skill_file.resolve().parent.name
        if name != parent_name:
            errors.append(f"Frontmatter 'name' ({name!r}) does not match parent directory ({parent_name!r}).")

    desc = fields.get("description", "")
    if not desc:
        errors.append("Missing required frontmatter field: 'description'.")
    else:
        if len(desc) > MAX_DESC_CHARS:
            errors.append(f"'description' is {len(desc)} chars (max {MAX_DESC_CHARS}).")
        elif len(desc) > HERMES_DESC_CHARS:
            msg = f"'description' is {len(desc)} chars (Hermes index clips above {HERMES_DESC_CHARS})."
            (errors if strict_hermes else warnings).append(msg)
        if not desc.startswith("Use when"):
            warnings.append("'description' should start with 'Use when' to state triggering conditions.")
        if strict_hermes and not desc.endswith("."):
            errors.append("'description' must end with a period under --strict-hermes.")

    if not body.strip():
        errors.append("Skill body after frontmatter is empty.")
    else:
        body_lines = body.strip().splitlines()
        if len(body_lines) > MAX_RECOMMENDED_BODY_LINES:
            warnings.append(
                f"Body has {len(body_lines)} lines (recommended <= {MAX_RECOMMENDED_BODY_LINES}; offload detail to references/)."
            )

    for lineno, line in enumerate(content.splitlines(), start=1):
        for pat in LOCAL_PATH_PATTERNS:
            hit = pat.search(line)
            if hit:
                errors.append(f"Line {lineno}: machine-local path detected ({hit.group(0)!r}); use repo-relative paths.")
                break

    skill_dir = skill_file.resolve().parent
    clean_body = re.sub(r"`[^`]*`", "", strip_fenced_blocks(body))
    for match in LINK_RE.finditer(clean_body):
        raw_target = match.group(1).strip()
        if raw_target.startswith("<") and ">" in raw_target:
            target = raw_target[1 : raw_target.index(">")]
        else:
            target = raw_target.split()[0] if raw_target else ""
        if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://")):
            continue
        if "<" in target or ">" in target:
            continue
        rel_path = target.split("#", 1)[0].split("?", 1)[0]
        if not rel_path:
            continue
        if not (skill_dir / rel_path).exists():
            errors.append(f"Broken relative link: {target!r} (expected at {skill_dir / rel_path}).")

    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate SKILL.md against agentskills.io and Hermes conventions.")
    parser.add_argument("paths", nargs="+", help="Path(s) to SKILL.md or skill directory.")
    parser.add_argument(
        "--strict-hermes",
        action="store_true",
        help="Fail on Hermes hardline rules (description > 60 chars or missing trailing period).",
    )
    args = parser.parse_args(argv)

    failed = False
    for raw in args.paths:
        target = Path(raw)
        errors, warnings = validate_skill(target, strict_hermes=args.strict_hermes)
        for w in warnings:
            print(f"WARN  {raw}: {w}", file=sys.stderr)
        for e in errors:
            print(f"ERROR {raw}: {e}", file=sys.stderr)
        if errors:
            failed = True
        else:
            print(f"OK    {raw}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
