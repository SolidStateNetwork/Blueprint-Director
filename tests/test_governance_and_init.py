#!/usr/bin/env python3
"""Governance, leak-prevention, skill-frontmatter, and initializer tests for Blueprint: Director."""
from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import init_project  # noqa: E402
import verify_blueprint  # noqa: E402


def _make_copy_ignore(ignored_rel: set[str]):
    def _ignore(directory: str, names: list[str]) -> set[str]:
        base = pathlib.Path(directory).relative_to(REPO_ROOT)
        skipped: set[str] = set()
        for name in names:
            if name == "__pycache__" or name.endswith(".pyc"):
                skipped.add(name)
                continue
            rel = (base / name).as_posix().lstrip("./")
            if rel in ignored_rel:
                skipped.add(name)
        return skipped

    return _ignore


class GovernanceAndInitTests(unittest.TestCase):
    def test_repository_passes_all_verification_checks(self) -> None:
        errors, warnings, messages = verify_blueprint.run_checks(REPO_ROOT, quiet=True)
        self.assertEqual(errors, 0, f"Unexpected errors: {messages}")
        self.assertEqual(warnings, 0, f"Unexpected warnings: {messages}")

    def test_verifier_detects_tampered_skill_secret_emdash_and_internal_token(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            copy_root = pathlib.Path(td) / "bp"
            shutil.copytree(
                REPO_ROOT,
                copy_root,
                ignore=_make_copy_ignore({".git", ".claude", ".codex", ".opencode", "workspace"}),
            )
            (copy_root / "workspace" / "inbox").mkdir(parents=True, exist_ok=True)
            (copy_root / "workspace" / "inbox" / ".gitkeep").write_text("", encoding="utf-8")

            # Tamper ssn-director SKILL.md frontmatter license and append an em dash.
            smd = copy_root / ".agents" / "skills" / "ssn-director" / "SKILL.md"
            smd_text = smd.read_text(encoding="utf-8").replace("license: MIT", "license: Apache-2.0", 1)
            smd.write_text(smd_text + "\nTampered \u2014 note\n", encoding="utf-8")

            # Plant fake secret, em dash, and dynamically built internal tokens in README.md.
            fake_key = "AIza" + ("0" * 35)
            internal_tok = "open" + "claw"
            internal_host = "node" + ".s" + "sn"
            (copy_root / "README.md").write_text(
                (copy_root / "README.md").read_text(encoding="utf-8")
                + f"\nBad \u2014 line {fake_key} {internal_tok} {internal_host}\n",
                encoding="utf-8",
            )

            # Em dash inside non-director .agents/ Markdown must NOT trigger an error.
            agent_doc = copy_root / ".agents" / "agents" / "ssn-architect.md"
            agent_doc.parent.mkdir(parents=True, exist_ok=True)
            existing_agent = agent_doc.read_text(encoding="utf-8") if agent_doc.is_file() else "# ssn-architect\n"
            agent_doc.write_text(existing_agent + "\nAllowed \u2014 dash\n", encoding="utf-8")

            errors, _warnings, messages = verify_blueprint.run_checks(copy_root, quiet=True)
            self.assertGreaterEqual(errors, 6, messages)
            joined = "\n".join(messages)
            self.assertIn("Invalid frontmatter license in ssn-director", joined)
            self.assertIn("Em dash (U+2014) forbidden in Markdown file: .agents/skills/ssn-director/SKILL.md", joined)
            self.assertIn("Em dash (U+2014) forbidden in Markdown file: README.md", joined)
            self.assertIn("Possible secret", joined)
            self.assertIn("Forbidden internal token detected in README.md", joined)
            self.assertNotIn("ssn-architect.md", joined)

    def test_init_project_creates_env_workspace_and_claude_mirror_without_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            copy_root = pathlib.Path(td) / "bp"
            shutil.copytree(
                REPO_ROOT,
                copy_root,
                ignore=_make_copy_ignore(
                    {
                        ".git",
                        ".claude",
                        ".codex",
                        ".opencode",
                        ".env",
                        ".agents/install-state.json",
                        ".agents/rules",
                    }
                ),
            )
            res = init_project.run_init(copy_root)
            self.assertTrue(res["ok"])
            self.assertTrue(res["created_env"])
            self.assertTrue((copy_root / ".env").is_file())
            for sub in ("inbox", "media", "out"):
                self.assertTrue((copy_root / "workspace" / sub).is_dir())
            mirrored = copy_root / ".claude" / "skills" / "ssn-director" / "SKILL.md"
            self.assertTrue(mirrored.is_file())
            self.assertFalse(mirrored.is_symlink())
            self.assertTrue((copy_root / ".agents" / "install-state.json").is_file())
            self.assertTrue((copy_root / ".claude" / "agents" / "ssn-architect.md").is_file())
            self.assertTrue((copy_root / ".claude" / "rules" / "stack-python.md").is_file())
            # Running init a second time must not overwrite existing .env.
            (copy_root / ".env").write_text("SSN_DIRECTOR_DEFAULT_CTA=keep-me\n", encoding="utf-8")
            res2 = init_project.run_init(copy_root)
            self.assertFalse(res2["created_env"])
            self.assertIn("keep-me", (copy_root / ".env").read_text(encoding="utf-8"))

    def test_doctor_allow_missing_ffmpeg(self) -> None:
        rc = init_project.run_doctor(root=REPO_ROOT, allow_missing_ffmpeg=True)
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
