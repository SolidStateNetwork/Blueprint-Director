#!/usr/bin/env python3
"""Deterministic integrity, secret, leak, skill-frontmatter, and syntax verifier for Blueprint: Director.

Usage:
  python3 -B scripts/verify_blueprint.py
  python3 -B scripts/verify_blueprint.py --quiet

Stdlib only (Python 3.10+). Zero network calls.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import py_compile
import re
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    ".claude",
    ".codex",
    ".opencode",
    "dist",
    "build",
    "shots",
    "workspace",
}
TEXT_SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".mp4", ".mp3", ".wav", ".pdf", ".woff2", ".pyc"}
CRLF_ALLOWED_SUFFIXES = {".bat", ".cmd", ".ps1"}
MAX_PY_LINES = 1100

EXPECTED_SKILLS: tuple[str, ...] = (
    "ssn-canvas",
    "ssn-dev",
    "ssn-director",
    "ssn-docs",
    "ssn-security",
    "ssn-ship",
)

REQUIRED_FILES: tuple[str, ...] = (
    "LICENSE",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "opencode.json",
    ".mcp.json",
    ".cursor/mcp.json",
    ".vscode/mcp.json",
    ".agents/hooks.json",
    ".agents/mcp/ssn-memory-mcp.mjs",
    ".github/copilot-instructions.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/workflows/ci.yml",
    ".cursor/rules/ssn-governance.mdc",
    ".cursor/rules/ssn-craft.mdc",
    ".ai/01-architecture.md",
    ".ai/02-blackbox-rules.md",
    ".ai/03-roadmap.md",
    ".ai/04-decisions.md",
    ".ai/05-patterns.md",
    ".env.example",
    "init-project.mjs",
    "verify-governance.mjs",
    "scripts/verify_blueprint.py",
    "scripts/init_project.py",
    ".agents/skills/ssn-director/LICENSE",
    ".agents/skills/ssn-director/SKILL.md",
    ".agents/skills/ssn-director/scripts/ssn_director_media.py",
    ".agents/skills/ssn-director/scripts/ssn_series_vault.py",
    ".agents/skills/ssn-director/scripts/ssn_director_titles.py",
)

JSON_FILES: tuple[str, ...] = (
    "opencode.json",
    ".mcp.json",
    ".cursor/mcp.json",
    ".vscode/mcp.json",
    ".agents/hooks.json",
)

MARKDOWN_LINK_CHECK_FILES: tuple[str, ...] = (
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".agents/skills/ssn-director/SKILL.md",
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("OpenAI API Key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}\b")),
    ("GitHub PAT", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Anthropic API Key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{32,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Stripe Live Key", re.compile(r"\bsk_live_[0-9A-Za-z]{24,}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("npm Token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
)

# Built dynamically so this template stays free of internal infrastructure strings.
INTERNAL_TLD_TOKEN = ".s" + "sn"
INTERNAL_TLD_RE = re.compile(re.escape(INTERNAL_TLD_TOKEN) + r"(?![a-z0-9_-])")

FORBIDDEN_INTERNAL_TOKENS: tuple[str, ...] = (
    "open" + "claw",
    "coder" + "-node",
    "vps" + "1",
    "vps" + "2",
    "lxc" + "230",
    INTERNAL_TLD_TOKEN,
    "/sr" + "v/",
)

FORBIDDEN_PY_PATTERNS: tuple[str, ...] = (
    "shell" + "=True",
    "metadata=" + "print:file=-",
)


def _iter_repo_files(root: pathlib.Path) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.is_symlink() or path.is_file():
            found.append(path)
    return found


def parse_frontmatter(skill_md: pathlib.Path) -> dict[str, str] | None:
    try:
        text = skill_md.read_text(encoding="utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None
    if not text.startswith("---\n"):
        return None
    end_idx = text.find("\n---\n", 4)
    if end_idx == -1:
        return None
    block = text[4:end_idx]
    fields: dict[str, str] = {}
    for line in block.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1].strip()
        fields[key.strip()] = val
    return fields


def _strip_fences(text: str) -> str:
    out: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if re.match(r"^\s*(?:```|~~~)", line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def run_checks(root: pathlib.Path = REPO_ROOT, *, quiet: bool = False) -> tuple[int, int, list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    def fail(msg: str) -> None:
        errors.append(msg)
        if not quiet:
            print(f"ERROR: {msg}", file=sys.stderr)

    # 1. Required files
    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            fail(f"Missing required file: {rel}")

    # 2. Valid JSON configs
    for rel in JSON_FILES:
        p = root / rel
        if not p.is_file():
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            fail(f"Invalid JSON in {rel}: {exc}")

    # 3. Symlink, CRLF, secret, zero-leak, em-dash, and Python checks
    all_files = _iter_repo_files(root)
    py_files: list[pathlib.Path] = []
    for path in all_files:
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            fail(f"Symlink forbidden in template repo: {rel}")
            continue
        if path.suffix.lower() in TEXT_SKIP_SUFFIXES:
            continue
        raw = path.read_bytes()
        if path.suffix.lower() not in CRLF_ALLOWED_SUFFIXES and b"\r\n" in raw:
            fail(f"CRLF line endings detected in {rel} (expected LF)")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            fail(f"Non-UTF-8 text file: {rel}")
            continue

        for label, rx in SECRET_PATTERNS:
            if rx.search(text):
                fail(f"Possible secret ({label}) in {rel}")

        low = text.lower()
        for tok in FORBIDDEN_INTERNAL_TOKENS:
            if tok == INTERNAL_TLD_TOKEN:
                # Avoid false positives on identifiers and CSS classes like .ssn-node or env.SSN_MEMORY_ROOT.
                if INTERNAL_TLD_RE.search(low):
                    fail(f"Forbidden internal token detected in {rel}")
            elif tok in low:
                fail(f"Forbidden internal token detected in {rel}")

        if path.suffix.lower() == ".md" and (
            not rel.startswith(".agents/") or rel.startswith(".agents/skills/ssn-director/")
        ):
            if "\u2014" in text:
                fail(f"Em dash (U+2014) forbidden in Markdown file: {rel}")

        if path.suffix.lower() == ".py":
            py_files.append(path)
            line_count = len(text.splitlines())
            if line_count > MAX_PY_LINES:
                fail(f"Python file exceeds {MAX_PY_LINES} lines ({line_count}): {rel}")
            if path.name != "verify_blueprint.py" and not rel.startswith("tests/"):
                for pat in FORBIDDEN_PY_PATTERNS:
                    if pat in text:
                        fail(f"Forbidden Python pattern {pat!r} in {rel}")

    # 4. Compile Python files into a temporary directory (never leave __pycache__ in repo)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        for idx, py_path in enumerate(py_files):
            try:
                py_compile.compile(
                    str(py_path),
                    cfile=str(tmp_root / f"{idx}_{py_path.stem}.pyc"),
                    doraise=True,
                )
            except py_compile.PyCompileError as exc:
                fail(f"Python syntax error in {py_path.relative_to(root).as_posix()}: {exc}")

    # 5. Deterministic bundled-skills verification (directory set, LICENSE, frontmatter)
    skills_dir = root / ".agents" / "skills"
    if not skills_dir.is_dir():
        fail("Missing required directory: .agents/skills")
    else:
        actual_dirs = sorted(
            d.name for d in skills_dir.iterdir() if d.is_dir() and not d.is_symlink()
        )
        expected_dirs = sorted(EXPECTED_SKILLS)
        if actual_dirs != expected_dirs:
            fail(f"Bundled skills mismatch: expected={expected_dirs} actual={actual_dirs}")
        for name in actual_dirs:
            sdir = skills_dir / name
            lic_file = sdir / "LICENSE"
            if not lic_file.is_file():
                fail(f"Skill missing LICENSE: {name}")
            else:
                try:
                    lic_text = lic_file.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    fail(f"Non-UTF-8 LICENSE in skill: {name}")
                    lic_text = ""
                if "MIT" not in lic_text or "SolidStateNetwork" not in lic_text:
                    fail(f"Skill LICENSE must reference MIT and SolidStateNetwork: {name}")
            smd = sdir / "SKILL.md"
            if not smd.is_file():
                fail(f"Skill missing SKILL.md: {name}")
                continue
            fm = parse_frontmatter(smd)
            if not fm:
                fail(f"Invalid YAML frontmatter in .agents/skills/{name}/SKILL.md")
                continue
            if fm.get("name") != name:
                fail(f"Frontmatter name mismatch in {name}: got {fm.get('name')!r}")
            desc = fm.get("description", "")
            if not desc or len(desc) > 1024 or "<" in desc or ">" in desc:
                fail(f"Invalid frontmatter description in {name}")
            if fm.get("license") != "MIT":
                fail(f"Invalid frontmatter license in {name}: expected 'MIT', got {fm.get('license')!r}")

    # 6. Relative Markdown links
    for rel in MARKDOWN_LINK_CHECK_FILES:
        md_path = root / rel
        if not md_path.is_file():
            continue
        body = _strip_fences(md_path.read_text(encoding="utf-8"))
        for match in MD_LINK_RE.finditer(body):
            target = match.group(1).strip().split("#", 1)[0].strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "data:")):
                continue
            resolved = (md_path.parent / target).resolve()
            if not resolved.exists():
                fail(f"Broken relative link in {rel}: {target}")

    if not quiet:
        if errors:
            print(f"VERIFICATION FAILED: {len(errors)} error(s), {len(warnings)} warning(s).", file=sys.stderr)
        else:
            print(
                f"VERIFICATION PASSED: {len(REQUIRED_FILES)} required files, "
                f"{len(EXPECTED_SKILLS)} bundled skills, {len(py_files)} Python files, "
                f"0 secrets, 0 internal leaks, 0 errors."
            )
    return len(errors), len(warnings), errors + warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Blueprint: Director integrity and bundled skills.")
    parser.add_argument("--quiet", action="store_true", help="Suppress stdout summary.")
    args = parser.parse_args(argv)

    err_count, _warn_count, _msgs = run_checks(REPO_ROOT, quiet=args.quiet)
    return 1 if err_count else 0


if __name__ == "__main__":
    sys.exit(main())
