import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "project-memory"
SKILL_MD = SKILL_DIR / "SKILL.md"
VALIDATOR = SKILL_DIR / "scripts" / "validate.py"
PM_CLI = SKILL_DIR / "scripts" / "pm.py"
INSTALLER = REPO_ROOT / "install.sh"


def run_validator(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_pm(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PM_CLI), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_installer(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["HOME"] = str(home)
    return subprocess.run(
        ["bash", str(INSTALLER), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestValidator(unittest.TestCase):
    def test_dogfood_project_memory_skill_strict(self) -> None:
        res = run_validator("--strict-hermes", str(SKILL_MD))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(res.stderr.strip(), "")
        self.assertIn("OK", res.stdout)

    def test_valid_block_scalar_and_directory_arg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "demo-skill"
            (skill_dir / "references").mkdir(parents=True)
            (skill_dir / "references" / "guide.md").write_text("# Guide\n", encoding="utf-8")
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: demo-skill\n"
                "description: >-\n"
                "  Use when working on demo-skill.\n"
                "---\n\n"
                "# Demo\n\nSee [guide](./references/guide.md).\n",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(skill_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertEqual(res.stderr.strip(), "")

    def test_rejects_leading_whitespace_before_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "bad-start"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text("\n---\nname: bad-start\ndescription: Use when testing.\n---\nBody\n", encoding="utf-8")
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("byte 0", res.stderr)

    def test_rejects_name_mismatch_and_invalid_chars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "valid-dir"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text("---\nname: Bad_Name\ndescription: Use when testing.\n---\nBody\n", encoding="utf-8")
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("Invalid 'name'", res.stderr)
            self.assertIn("does not match parent directory", res.stderr)

    def test_description_hermes_length_warning_and_strict_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "long-desc"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            long_desc = "Use when working on a repository with a description slightly over sixty chars."
            f.write_text(f"---\nname: long-desc\ndescription: {long_desc}\n---\nBody\n", encoding="utf-8")

            warn_res = run_validator(str(f))
            self.assertEqual(warn_res.returncode, 0)
            self.assertIn("WARN", warn_res.stderr)

            strict_res = run_validator("--strict-hermes", str(f))
            self.assertEqual(strict_res.returncode, 1)
            self.assertIn("ERROR", strict_res.stderr)

    def test_rejects_description_over_1024_chars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "huge-desc"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            huge_desc = "Use when " + ("a" * 1020) + "."
            f.write_text(f"---\nname: huge-desc\ndescription: {huge_desc}\n---\nBody\n", encoding="utf-8")
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("max 1024", res.stderr)

    def test_rejects_machine_local_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "local-path"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text(
                "---\nname: local-path\ndescription: Use when testing.\n---\n"
                "Open /home/alice/secret or C:\\Users\\alice\\file.txt\n",
                encoding="utf-8",
            )
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("machine-local path", res.stderr)

    def test_rejects_broken_relative_link_and_ignores_code_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "link-check"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text(
                "---\nname: link-check\ndescription: Use when testing.\n---\n"
                "Inline `[ignored](./does-not-exist.md)`.\n"
                "Real [broken](./references/missing.md).\n",
                encoding="utf-8",
            )
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("./references/missing.md", res.stderr)
            self.assertNotIn("does-not-exist.md", res.stderr)

    def test_warns_when_body_exceeds_200_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "long-body"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            body = "\n".join(f"line {i}" for i in range(205))
            f.write_text(f"---\nname: long-body\ndescription: Use when testing.\n---\n{body}\n", encoding="utf-8")
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 0)
            self.assertIn("WARN", res.stderr)
            self.assertIn("205 lines", res.stderr)

    def test_parses_multiline_quoted_and_inline_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "yaml-edge"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text(
                "---\n"
                "name: yaml-edge  # inline comment\n"
                'description: "Use when working on\n'
                '  yaml-edge: strict."\n'
                "---\n\n"
                "# Body\n",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(f))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertEqual(res.stderr.strip(), "")

    def test_rejects_unclosed_quote_duplicate_key_and_unquoted_colon(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "bad-yaml"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text(
                "---\n"
                "name: bad-yaml\n"
                "name: bad-yaml\n"
                "description: Use when testing: unquoted colon.\n"
                'extra: "unclosed\n'
                "---\n\n"
                "# Body\n",
                encoding="utf-8",
            )
            res = run_validator(str(f))
            self.assertEqual(res.returncode, 1)
            self.assertIn("Duplicate frontmatter key", res.stderr)
            self.assertIn("Unquoted ': '", res.stderr)
            self.assertIn("unclosed", res.stderr)

    def test_warns_on_commit_hash_without_hex_color_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "sha-check"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            f.write_text(
                "---\nname: sha-check\ndescription: Use when testing.\n---\n"
                "Brand color #14A1C5 and commit default are fine.\n"
                "Regression fixed in commit `b1a5937`.\n",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(f))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("b1a5937", res.stderr)
            self.assertNotIn("14A1C5", res.stderr)
            self.assertNotIn("default", res.stderr)

    def test_accepts_in_repo_sibling_related_skill_link_and_backticked_global_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_root = Path(tmp) / ".agents" / "skills"
            sibling = skills_root / "domain-guide"
            main_skill = skills_root / "my-app"
            sibling.mkdir(parents=True)
            main_skill.mkdir(parents=True)
            (sibling / "SKILL.md").write_text(
                "---\nname: domain-guide\ndescription: Use when styling domain UI.\n---\n# Guide\n",
                encoding="utf-8",
            )
            f = main_skill / "SKILL.md"
            f.write_text(
                "---\nname: my-app\ndescription: Use when working on my-app.\n---\n"
                "## Related Skills\n"
                "- `legacy-global-skill` — older global skill.\n"
                "- [domain-guide](../domain-guide/SKILL.md) — UI rules.\n",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(f))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertEqual(res.stderr.strip(), "")

            f.write_text(
                "---\nname: my-app\ndescription: Use when working on my-app.\n---\n"
                "## Related Skills\n"
                "- [missing](../missing-skill/SKILL.md) — broken.\n",
                encoding="utf-8",
            )
            bad = run_validator("--strict-hermes", str(f))
            self.assertEqual(bad.returncode, 1)
            self.assertIn("../missing-skill/SKILL.md", bad.stderr)

    def test_rejects_flat_markdown_skill_filename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_root = Path(tmp) / ".agents" / "skills"
            skills_root.mkdir(parents=True)
            flat_file = skills_root / "api-be-fe-integration.md"
            flat_file.write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE APIs.\n---\n# Playbook\n",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(flat_file))
            self.assertEqual(res.returncode, 1)
            self.assertIn("must be named 'SKILL.md'", res.stderr)

            proper_dir = skills_root / "api-be-fe-integration"
            proper_dir.mkdir()
            proper_file = proper_dir / "SKILL.md"
            proper_file.write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE APIs.\n---\n# Playbook\n",
                encoding="utf-8",
            )
            ok = run_validator("--strict-hermes", str(proper_file))
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)


class TestInstaller(unittest.TestCase):
    def test_dry_run_makes_no_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".gemini" / "config").mkdir(parents=True)
            res = run_installer(home, "--dry-run")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("[dry-run]", res.stdout)
            self.assertFalse((home / ".gemini" / "config" / "skills" / "project-memory").exists())
            self.assertFalse((home / ".agents" / "skills" / "project-memory").exists())

    def test_autodetect_install_idempotent_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".gemini" / "config").mkdir(parents=True)
            (home / ".hermes").mkdir(parents=True)

            first = run_installer(home)
            self.assertEqual(first.returncode, 0, msg=first.stderr)

            agy_link = home / ".gemini" / "config" / "skills" / "project-memory"
            hermes_link = home / ".hermes" / "skills" / "project-memory"
            agents_link = home / ".agents" / "skills" / "project-memory"
            claude_link = home / ".claude" / "skills" / "project-memory"

            self.assertTrue(agy_link.is_symlink())
            self.assertEqual(os.readlink(agy_link), str(SKILL_DIR))
            self.assertTrue(hermes_link.is_symlink())
            self.assertTrue(agents_link.is_symlink())
            self.assertFalse(claude_link.exists())

            second = run_installer(home)
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            self.assertIn("already linked", second.stdout)

            # Foreign symlink in .claude must remain untouched during uninstall
            foreign = home / "other-skill"
            foreign.mkdir()
            claude_link.parent.mkdir(parents=True)
            claude_link.symlink_to(foreign)

            uninstalled = run_installer(home, "--uninstall")
            self.assertEqual(uninstalled.returncode, 0, msg=uninstalled.stderr)
            self.assertFalse(agy_link.exists())
            self.assertFalse(hermes_link.exists())
            self.assertFalse(agents_link.exists())
            self.assertTrue(claude_link.is_symlink())
            self.assertEqual(os.readlink(claude_link), str(foreign))

    def test_refuses_to_overwrite_existing_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            existing = home / ".agents" / "skills" / "project-memory"
            existing.mkdir(parents=True)
            res = run_installer(home, "--target", "agents")
            self.assertEqual(res.returncode, 1)
            self.assertIn("refusing to overwrite", res.stderr)


class TestPmCli(unittest.TestCase):
    def test_status_on_empty_repo_suggests_init(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = run_pm("status", tmp)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("/project-memory init", res.stdout)
            self.assertIn("AGENTS.md trigger: missing", res.stdout)

    def test_status_reports_valid_and_invalid_skills_and_stray_flat_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            ok_dir = repo / ".agents" / "skills" / "bff-api-development"
            ok_dir.mkdir(parents=True)
            (ok_dir / "SKILL.md").write_text(
                "---\nname: bff-api-development\ndescription: Use when building BFF APIs.\n---\n# BFF\n",
                encoding="utf-8",
            )
            bad_dir = repo / ".agents" / "skills" / "broken-skill"
            bad_dir.mkdir(parents=True)
            (bad_dir / "SKILL.md").write_text(
                "---\nname: wrong-name\ndescription: Missing trigger\n---\n# Broken\n",
                encoding="utf-8",
            )
            (repo / ".agents" / "skills" / "flat-mistake.md").write_text("# Stray\n", encoding="utf-8")

            res = run_pm("status", str(repo))
            self.assertEqual(res.returncode, 1)
            self.assertIn("bff-api-development: OK", res.stdout)
            self.assertIn("broken-skill: ERROR", res.stdout)
            self.assertIn("flat-mistake.md", res.stderr)

    def test_wire_dry_run_makes_no_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            s = repo / ".agents" / "skills" / "api-be-fe-integration"
            s.mkdir(parents=True)
            (s / "SKILL.md").write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE.\n---\n# API\n",
                encoding="utf-8",
            )
            res = run_pm("wire", str(repo), "--dry-run")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("[dry-run]", res.stdout)
            self.assertFalse((repo / ".claude").exists())
            self.assertFalse((repo / "AGENTS.md").exists())

    def test_wire_links_claude_updates_agents_md_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            s = repo / ".agents" / "skills" / "api-be-fe-integration"
            s.mkdir(parents=True)
            (s / "SKILL.md").write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE.\n---\n# API\n",
                encoding="utf-8",
            )
            (repo / "AGENTS.md").write_text("# Repo Rules\n", encoding="utf-8")

            first = run_pm("wire", str(repo))
            self.assertEqual(first.returncode, 0, msg=first.stderr)
            link = repo / ".claude" / "skills" / "api-be-fe-integration"
            self.assertTrue(link.is_symlink())
            self.assertEqual(os.readlink(link), "../../.agents/skills/api-be-fe-integration")
            self.assertIn("project-memory", (repo / "AGENTS.md").read_text(encoding="utf-8"))

            second = run_pm("wire", str(repo))
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            self.assertIn("already linked", second.stdout)
            self.assertIn("already present", second.stdout)

    def test_wire_refuses_to_overwrite_non_symlink_in_claude_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            s = repo / ".agents" / "skills" / "api-be-fe-integration"
            s.mkdir(parents=True)
            (s / "SKILL.md").write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE.\n---\n# API\n",
                encoding="utf-8",
            )
            existing = repo / ".claude" / "skills" / "api-be-fe-integration"
            existing.mkdir(parents=True)
            res = run_pm("wire", str(repo), "--skip-agents-md")
            self.assertEqual(res.returncode, 1)
            self.assertIn("refusing to overwrite", res.stderr)


if __name__ == "__main__":
    unittest.main()
