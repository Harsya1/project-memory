import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "project-memory"
SKILL_MD = SKILL_DIR / "SKILL.md"
SCRIPTS_DIR = SKILL_DIR / "scripts"
VALIDATOR = SCRIPTS_DIR / "validate.py"
PM_CLI = SCRIPTS_DIR / "pm.py"
INSTALLER_PY = REPO_ROOT / "install.py"
INSTALLER_SH = REPO_ROOT / "install.sh"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _links import (  # noqa: E402
    create_dir_link,
    is_link_or_junction,
    is_unc_path,
    link_matches_target,
    remove_link_safely,
)


def make_home_env(home: Path | None, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    if home is not None:
        env["HOME"] = str(home)
        env["USERPROFILE"] = str(home)
    if extra:
        env.update(extra)
    return env


def run_validator(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_pm(
    *args: str,
    home: Path | None = None,
    pm_script: Path = PM_CLI,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(pm_script), *args],
        capture_output=True,
        text=True,
        env=make_home_env(home, extra_env),
        check=False,
    )


def run_installer(home: Path, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(INSTALLER_PY), *args],
        capture_output=True,
        text=True,
        env=make_home_env(home, extra_env),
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

    def test_rejects_stripped_placeholders_without_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "placeholder-check"
            skill_dir.mkdir()
            f = skill_dir / "SKILL.md"
            # Valid constructs must NOT trigger false positives
            f.write_text(
                "---\n"
                "name: placeholder-check\n"
                "description: Use when testing placeholders.\n"
                "author: Harsya1 (github.com/Harsya1)\n"
                "metadata:\n"
                "  hermes:\n"
                "    category: software-development\n"
                "    tags: [skills, memory]\n"
                "---\n\n"
                "Docs: https://example.com/a/b, block `//` redirects, CommonMark `` `code` ``.\n"
                "```ts\n// comment inside fence\nconst x = '';\n```\n",
                encoding="utf-8",
            )
            ok = run_validator("--strict-hermes", str(f))
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            self.assertEqual(ok.stderr.strip(), "")

            # Stripped placeholders MUST fail
            f.write_text(
                "---\nname: placeholder-check\ndescription: Use when testing placeholders.\n---\n"
                "Target: .agents/skills//SKILL.md\n"
                "Run `` command.\n"
                "Banner: project-memory: Skill '' created!\n",
                encoding="utf-8",
            )
            bad = run_validator("--strict-hermes", str(f))
            self.assertEqual(bad.returncode, 1)
            self.assertIn("empty path segment '//'", bad.stderr)
            self.assertIn("empty inline backticks", bad.stderr)
            self.assertIn("empty Skill '' banner", bad.stderr)

    def test_warns_on_oversized_body_incident_log_and_references_sprawl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "advisory-check"
            refs_dir = skill_dir / "references"
            refs_dir.mkdir(parents=True)
            for idx in range(61):
                (refs_dir / f"r{idx}.md").write_text("# Ref\n", encoding="utf-8")
            f = skill_dir / "SKILL.md"
            filler = ("x" * 200 + "\n") * 125  # 25,125 chars (> 24,000)
            f.write_text(
                "---\nname: advisory-check\ndescription: Use when testing advisories.\n---\n"
                "Colors #000000 and #14A1C5 are safe.\n"
                "Fixed PR #1, PR #2, issue #3, #4, and #5.\n"
                f"{filler}",
                encoding="utf-8",
            )
            res = run_validator("--strict-hermes", str(f))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("oversized-body", res.stderr)
            self.assertIn("references-sprawl", res.stderr)
            self.assertIn("incident-log-shape", res.stderr)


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

            self.assertTrue(is_link_or_junction(agy_link))
            self.assertTrue(link_matches_target(agy_link, SKILL_DIR))
            self.assertTrue(is_link_or_junction(hermes_link))
            self.assertTrue(is_link_or_junction(agents_link))
            self.assertFalse(claude_link.exists())

            second = run_installer(home)
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            self.assertIn("already linked", second.stdout)

            # Foreign link in .claude must remain untouched during uninstall
            foreign = home / "other-skill"
            foreign.mkdir()
            create_dir_link(claude_link, foreign)

            uninstalled = run_installer(home, "--uninstall")
            self.assertEqual(uninstalled.returncode, 0, msg=uninstalled.stderr)
            self.assertFalse(is_link_or_junction(agy_link))
            self.assertFalse(is_link_or_junction(hermes_link))
            self.assertFalse(is_link_or_junction(agents_link))
            self.assertTrue(is_link_or_junction(claude_link))
            self.assertTrue(link_matches_target(claude_link, foreign))

    def test_copy_mode_and_safe_uninstall_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            res = run_installer(home, "--target", "agents", "--copy")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            dest = home / ".agents" / "skills" / "project-memory"
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertFalse(is_link_or_junction(dest))

            # Without --force, copied dir is preserved
            keep = run_installer(home, "--uninstall", "--target", "agents")
            self.assertEqual(keep.returncode, 0, msg=keep.stderr)
            self.assertTrue(dest.is_dir())
            self.assertIn("--force", keep.stdout)

            # With --force, copied project-memory dir is cleanly removed
            removed = run_installer(home, "--uninstall", "--force", "--target", "agents")
            self.assertEqual(removed.returncode, 0, msg=removed.stderr)
            self.assertFalse(dest.exists())

    @unittest.skipIf(os.name == "nt", "POSIX shell wrapper")
    def test_install_sh_wrapper_forwards_to_install_py(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            ver = subprocess.run(
                ["bash", str(INSTALLER_SH), "--version"],
                capture_output=True,
                text=True,
                env=make_home_env(home),
                check=False,
            )
            self.assertEqual(ver.returncode, 0, msg=ver.stderr)
            self.assertIn("project-memory 1.1.1", ver.stdout)

            dry = subprocess.run(
                ["bash", str(INSTALLER_SH), "--dry-run"],
                capture_output=True,
                text=True,
                env=make_home_env(home),
                check=False,
            )
            self.assertEqual(dry.returncode, 0, msg=dry.stderr)
            self.assertIn("[dry-run]", dry.stdout)

    def test_links_helper_refuses_real_dir_and_detects_unc(self) -> None:
        self.assertTrue(is_unc_path(Path(r"\\server\share\skills")))
        self.assertFalse(is_unc_path(REPO_ROOT))
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = Path(tmp) / "real"
            real_dir.mkdir()
            with self.assertRaises(ValueError):
                remove_link_safely(real_dir)
            self.assertTrue(real_dir.is_dir())

    def test_opencode_target_installs_skill_and_command_and_uninstalls_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            oc_dir = root / "custom-opencode"
            env = {"OPENCODE_CONFIG_DIR": str(oc_dir)}

            first = run_installer(home, "--target", "opencode", extra_env=env)
            self.assertEqual(first.returncode, 0, msg=first.stderr)
            skill_dest = oc_dir / "skills" / "project-memory"
            cmd_dest = oc_dir / "commands" / "project-memory.md"
            self.assertTrue(is_link_or_junction(skill_dest))
            self.assertTrue(cmd_dest.is_file())
            self.assertIn("$ARGUMENTS", cmd_dest.read_text(encoding="utf-8"))

            second = run_installer(home, "--target", "opencode", extra_env=env)
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            self.assertIn("already linked", second.stdout)

            uninst = run_installer(home, "--uninstall", "--target", "opencode", extra_env=env)
            self.assertEqual(uninst.returncode, 0, msg=uninst.stderr)
            self.assertFalse(skill_dest.exists())
            self.assertFalse(cmd_dest.exists())

            # Customized command file must NOT be deleted on uninstall without --force
            cmd_dest.parent.mkdir(parents=True, exist_ok=True)
            cmd_dest.write_text("---\ndescription: Custom\n---\nMy custom command\n", encoding="utf-8")
            keep = run_installer(home, "--uninstall", "--target", "opencode", extra_env=env)
            self.assertEqual(keep.returncode, 0, msg=keep.stderr)
            self.assertTrue(cmd_dest.is_file())
            self.assertIn("customized", keep.stdout)

            forced = run_installer(home, "--uninstall", "--force", "--target", "opencode", extra_env=env)
            self.assertEqual(forced.returncode, 0, msg=forced.stderr)
            self.assertFalse(cmd_dest.exists())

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
            self.assertTrue(is_link_or_junction(link))
            self.assertTrue(link_matches_target(link, s))
            if os.name != "nt":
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

    def test_status_and_wire_detect_hermes_trust_and_require_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            repo = root / "my-repo"
            (home / ".hermes").mkdir(parents=True)
            (repo / ".agents" / "skills" / "demo-flow").mkdir(parents=True)
            (repo / ".agents" / "skills" / "demo-flow" / "SKILL.md").write_text(
                "---\nname: demo-flow\ndescription: Use when running demo flow.\n---\n# Demo\n",
                encoding="utf-8",
            )
            cfg = home / ".hermes" / "config.yaml"
            cfg.write_text("skills:\n  trusted_project_dirs:\n    - /some/other/repo\n", encoding="utf-8")

            st_missing = run_pm("status", str(repo), home=home)
            self.assertEqual(st_missing.returncode, 0, msg=st_missing.stderr)
            self.assertIn("Hermes trust: missing", st_missing.stdout)

            # Default wire advises without mutating trust; --trust-hermes --dry-run previews command
            wire_adv = run_pm("wire", str(repo), "--dry-run", home=home)
            self.assertEqual(wire_adv.returncode, 0, msg=wire_adv.stderr)
            self.assertIn("hermes skills trust", wire_adv.stdout)
            self.assertIn("--trust-hermes", wire_adv.stdout)

            wire_opt = run_pm("wire", str(repo), "--dry-run", "--trust-hermes", home=home)
            self.assertEqual(wire_opt.returncode, 0, msg=wire_opt.stderr)
            self.assertIn(f"[dry-run] hermes skills trust {repo.resolve()}", wire_opt.stdout)

            # Once listed in trusted_project_dirs, status reports trusted
            cfg.write_text(
                f"skills:\n  trusted_project_dirs:\n    - {repo.resolve()}\n",
                encoding="utf-8",
            )
            st_ok = run_pm("status", str(repo), home=home)
            self.assertEqual(st_ok.returncode, 0, msg=st_ok.stderr)
            self.assertIn("Hermes trust: trusted", st_ok.stdout)


class TestDoctorAndUpdate(unittest.TestCase):
    def test_doctor_healthy_on_valid_repo_and_global_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            repo = root / "my-repo"
            (home / ".hermes").mkdir(parents=True)
            (home / ".hermes" / "config.yaml").write_text(
                f"skills:\n  write_approval: true\n  trusted_project_dirs:\n    - {repo.resolve()}\n",
                encoding="utf-8",
            )
            install_res = run_installer(home, "--target", "agents,hermes")
            self.assertEqual(install_res.returncode, 0, msg=install_res.stderr)

            skill = repo / ".agents" / "skills" / "api-be-fe-integration"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "---\nname: api-be-fe-integration\ndescription: Use when wiring FE to BE.\n---\n# API\n",
                encoding="utf-8",
            )
            wire_res = run_pm("wire", str(repo), home=home)
            self.assertEqual(wire_res.returncode, 0, msg=wire_res.stderr)

            doc = run_pm("doctor", str(repo), home=home)
            self.assertEqual(doc.returncode, 0, msg=doc.stdout + doc.stderr)
            self.assertIn("Verdict: HEALTHY", doc.stdout)
            self.assertIn("Hermes skills.write_approval is enabled", doc.stdout)
            self.assertIn("Hermes project trust enabled", doc.stdout)

    def test_doctor_unhealthy_on_dangling_global_link_and_warns_write_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            gone = root / "deleted-target"
            gone.mkdir()
            dangling = home / ".agents" / "skills" / "project-memory"
            create_dir_link(dangling, gone)
            gone.rmdir()

            # Also install into ~/.hermes without write_approval enabled
            (home / ".hermes").mkdir(parents=True)
            create_dir_link(home / ".hermes" / "skills" / "project-memory", SKILL_DIR)

            doc = run_pm("doctor", home=home)
            self.assertEqual(doc.returncode, 1)
            self.assertIn("Verdict: UNHEALTHY", doc.stdout)
            self.assertIn("dangling link", doc.stdout)
            self.assertIn("write_approval is not enabled", doc.stdout)

    def test_update_check_dirty_refusal_and_fast_forward_with_local_bare_remote(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bare = root / "origin.git"
            work1 = root / "clone1"
            work2 = root / "clone2"

            def git(cwd: Path, *args: str) -> None:
                res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
                self.assertEqual(res.returncode, 0, msg=f"git {args} failed: {res.stderr}")

            bare.mkdir()
            git(bare, "init", "--bare", "-b", "v1")
            work1.mkdir()
            git(work1, "init", "-b", "v1")
            shutil.copytree(SKILL_DIR, work1 / "skills" / "project-memory")
            skill_md_1 = work1 / "skills" / "project-memory" / "SKILL.md"
            skill_md_1.write_text(
                re.sub(r"version:\s*\S+", "version: 1.0.9", skill_md_1.read_text(encoding="utf-8"), count=1),
                encoding="utf-8",
            )
            git(work1, "add", ".")
            git(work1, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "v1.0.9")
            git(work1, "remote", "add", "origin", str(bare))
            git(work1, "push", "-u", "origin", "v1")

            # Clone 2 pushes version 1.1.0 to bare origin
            res_clone = subprocess.run(
                ["git", "clone", "-b", "v1", str(bare), str(work2)], capture_output=True, text=True, check=False
            )
            self.assertEqual(res_clone.returncode, 0, msg=res_clone.stderr)
            skill_md_2 = work2 / "skills" / "project-memory" / "SKILL.md"
            skill_md_2.write_text(
                re.sub(r"version:\s*\S+", "version: 1.1.0", skill_md_2.read_text(encoding="utf-8"), count=1),
                encoding="utf-8",
            )
            git(work2, "add", ".")
            git(work2, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "v1.1.0")
            git(work2, "push", "origin", "v1")

            pm_in_work1 = work1 / "skills" / "project-memory" / "scripts" / "pm.py"

            # --check sees 1 commit behind without mutating work1
            chk = run_pm("update", "--check", pm_script=pm_in_work1)
            self.assertEqual(chk.returncode, 0, msg=chk.stderr)
            self.assertIn("Update available: 1 commit(s) behind", chk.stdout)

            # Dirty working tree refuses update
            dirty_file = work1 / "dirty.txt"
            dirty_file.write_text("uncommitted\n", encoding="utf-8")
            refused = run_pm("update", pm_script=pm_in_work1)
            self.assertEqual(refused.returncode, 1)
            self.assertIn("uncommitted changes", refused.stderr)
            dirty_file.unlink()

            # Clean update fast-forwards and reports old -> new version
            applied = run_pm("update", pm_script=pm_in_work1)
            self.assertEqual(applied.returncode, 0, msg=applied.stderr)
            self.assertIn("v1.0.9 -> v1.1.0", applied.stdout)

            # Second update reports already up to date
            again = run_pm("update", pm_script=pm_in_work1)
            self.assertEqual(again.returncode, 0, msg=again.stderr)
            self.assertIn("Already up to date", again.stdout)

    def test_update_on_standalone_copy_prints_upgrade_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "project-memory"
            shutil.copytree(SKILL_DIR, copy_dir)
            res = run_pm("update", pm_script=copy_dir / "scripts" / "pm.py")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertIn("standalone non-git copy", res.stdout)
            self.assertIn("npx skills add Harsya1/project-memory", res.stdout)

    def test_doctor_checks_opencode_slash_command_present_missing_and_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            oc_dir = root / "opencode-cfg"
            oc_dir.mkdir(parents=True)
            env = {"OPENCODE_CONFIG_DIR": str(oc_dir)}

            # Missing command -> WARN
            missing = run_pm("doctor", home=home, extra_env=env)
            self.assertEqual(missing.returncode, 0, msg=missing.stdout + missing.stderr)
            self.assertIn("[opencode] slash command missing", missing.stdout)

            # Installed via install.py -> PASS
            inst = run_installer(home, "--target", "opencode", extra_env=env)
            self.assertEqual(inst.returncode, 0, msg=inst.stderr)
            ok = run_pm("doctor", home=home, extra_env=env)
            self.assertEqual(ok.returncode, 0, msg=ok.stdout + ok.stderr)
            self.assertIn("[opencode] slash command installed", ok.stdout)

            # Stale / modified copy -> WARN
            cmd_dest = oc_dir / "commands" / "project-memory.md"
            cmd_dest.unlink()
            cmd_dest.write_text("---\ndescription: Old\n---\nStale\n", encoding="utf-8")
            stale = run_pm("doctor", home=home, extra_env=env)
            self.assertEqual(stale.returncode, 0, msg=stale.stdout + stale.stderr)
            self.assertIn("differs from bundled asset", stale.stdout)


if __name__ == "__main__":
    unittest.main()
