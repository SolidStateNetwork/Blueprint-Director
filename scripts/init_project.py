#!/usr/bin/env python3
"""Cross-platform workspace initializer and FFmpeg doctor for Blueprint: Director.

Usage:
  python3 -B scripts/init_project.py
  python3 -B scripts/init_project.py --doctor
  python3 -B scripts/init_project.py --doctor --allow-missing-ffmpeg
  python3 -B scripts/init_project.py --clean

Stdlib only (Python 3.10+). Creates zero OS symlinks.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED_FILTERS: tuple[str, ...] = (
    "scdet",
    "volumedetect",
    "signalstats",
    "sidechaincompress",
    "loudnorm",
)
SUBTITLE_FILTERS: tuple[str, ...] = ("ass", "drawtext")


def _copy_skill_tree(src: pathlib.Path, dst: pathlib.Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        symlinks=False,
    )


def _install_pre_commit_hook(root: pathlib.Path) -> str:
    git_dir = root / ".git"
    if not git_dir.exists():
        return "skipped (not a git repository)"
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--git-path", "hooks"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return "skipped (git hooks path unavailable)"
        hooks_path = pathlib.Path(proc.stdout.strip())
        if not hooks_path.is_absolute():
            hooks_path = (root / hooks_path).resolve()
    except OSError:
        return "skipped (git executable missing)"

    hooks_path.mkdir(parents=True, exist_ok=True)
    hook_file = hooks_path / "pre-commit"
    marker = "scripts/verify_blueprint.py"
    snippet = "python3 -B scripts/verify_blueprint.py || exit 1\n"
    if hook_file.is_file():
        existing = hook_file.read_text(encoding="utf-8", errors="replace")
        if marker in existing:
            return "already installed"
        updated = existing.rstrip("\n") + "\n" + snippet
    else:
        updated = "#!/usr/bin/env sh\nset -eu\n" + snippet
    hook_file.write_text(updated, encoding="utf-8", newline="\n")
    try:
        mode = hook_file.stat().st_mode
        os.chmod(hook_file, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass
    return f"installed ({hook_file})"


def run_init(root: pathlib.Path = REPO_ROOT) -> dict[str, object]:
    # 1. Preserve Director .env.example before Node initializer runs.
    env_example = root / ".env.example"
    env_file = root / ".env"
    created_env = False
    if env_example.is_file() and not env_file.exists():
        shutil.copyfile(env_example, env_file)
        created_env = True

    # 2. Ensure Director workspace directories exist.
    ws_dirs: list[str] = []
    for sub in ("inbox", "media", "out"):
        d = root / "workspace" / sub
        d.mkdir(parents=True, exist_ok=True)
        ws_dirs.append(d.relative_to(root).as_posix())

    # 3. Delegate harness compilation and skill mirroring to init-project.mjs when available.
    node_bin = shutil.which("node")
    node_init_script = root / "init-project.mjs"
    mirrored: object
    compiled: object = None
    used_node_init = False
    if node_bin and node_init_script.is_file():
        proc = subprocess.run(
            [node_bin, str(node_init_script), "--stack", "py", "--json"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            raise RuntimeError(f"init-project.mjs failed with exit {proc.returncode}: {detail}")
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"init-project.mjs returned invalid JSON: {exc}") from exc
        mirrored = payload.get("mirrored")
        compiled = payload.get("compiled")
        used_node_init = True
    else:
        mirrored_list: list[str] = []
        src_skills = root / ".agents" / "skills"
        if src_skills.is_dir():
            for child in sorted(src_skills.iterdir()):
                if child.is_dir() and not child.is_symlink() and (child / "SKILL.md").is_file():
                    _copy_skill_tree(child, root / ".claude" / "skills" / child.name)
                    mirrored_list.append(child.name)
        mirrored = mirrored_list

    # 4. Chain Python blueprint verification into pre-commit (preserving Node hook if present).
    hook_status = _install_pre_commit_hook(root)
    return {
        "ok": True,
        "created_env": created_env,
        "workspace_dirs": ws_dirs,
        "node_init": used_node_init,
        "mirrored": mirrored,
        "compiled": compiled,
        "mirrored_claude_skills": mirrored,
        "pre_commit_hook": hook_status,
    }


def run_clean(root: pathlib.Path = REPO_ROOT) -> int:
    node_bin = shutil.which("node")
    node_init_script = root / "init-project.mjs"
    if node_bin and node_init_script.is_file():
        proc = subprocess.run(
            [node_bin, str(node_init_script), "--clean"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.stdout:
            print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        return proc.returncode

    claude_skills = root / ".claude" / "skills"
    if claude_skills.exists():
        shutil.rmtree(claude_skills)
        print("[OK] Removed .claude/skills")
    else:
        print("[OK] Nothing to clean (.claude/skills not present)")
    return 0


def run_doctor(root: pathlib.Path = REPO_ROOT, *, allow_missing_ffmpeg: bool = False) -> int:
    ok = True
    py_ver = sys.version_info
    if py_ver < (3, 10):
        print(f"[FAIL] Python >= 3.10 required, found {py_ver.major}.{py_ver.minor}.{py_ver.micro}")
        ok = False
    else:
        print(f"[OK] Python {py_ver.major}.{py_ver.minor}.{py_ver.micro}")

    node_bin = shutil.which("node")
    node_init_script = root / "init-project.mjs"
    if node_bin and node_init_script.is_file():
        node_proc = subprocess.run(
            [node_bin, str(node_init_script), "--doctor"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if node_proc.returncode == 0:
            print("[OK] Node initializer doctor passed (init-project.mjs --doctor)")
        else:
            print("[FAIL] Node initializer doctor failed (init-project.mjs --doctor)")
            detail = (node_proc.stderr or node_proc.stdout).strip()
            if detail:
                print(detail)
            ok = False

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        print("[WARN] ffmpeg/ffprobe not found on PATH.")
        print("       Install via: apt install ffmpeg fonts-liberation2 (Linux) | brew install ffmpeg (macOS) | winget install Gyan.FFmpeg (Windows)")
        if not allow_missing_ffmpeg:
            ok = False
        return 0 if ok else 1

    print(f"[OK] ffmpeg: {ffmpeg_bin}")
    print(f"[OK] ffprobe: {ffprobe_bin}")

    proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-filters"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print("[FAIL] Could not enumerate ffmpeg filters.")
        return 1

    filter_names: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            filter_names.add(parts[1])

    for name in REQUIRED_FILTERS:
        if name in filter_names:
            print(f"[OK] filter '{name}' available")
        else:
            print(f"[FAIL] required filter '{name}' missing")
            ok = False

    has_sub = [name for name in SUBTITLE_FILTERS if name in filter_names]
    if "ass" in has_sub:
        print("[OK] subtitle/title filter 'ass' (libass) available")
    else:
        print("[FAIL] 'ass' (libass) filter missing (required for render-end-card and render-captions)")
        ok = False
    if "drawtext" in has_sub:
        print("[OK] optional filter 'drawtext' available (labels on contact sheets and QA strips)")
    else:
        print("[WARN] optional filter 'drawtext' missing (contact sheets still work without labels)")

    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize Blueprint: Director workspace, clean outputs, or check toolchain.")
    parser.add_argument("--doctor", action="store_true", help="Inspect Python, Node doctor, ffmpeg, ffprobe, and required filters.")
    parser.add_argument(
        "--allow-missing-ffmpeg",
        action="store_true",
        help="Return exit code 0 in --doctor when ffmpeg/ffprobe are not yet installed.",
    )
    parser.add_argument("--clean", action="store_true", help="Clean generated harness files via init-project.mjs --clean.")
    args = parser.parse_args(argv)

    if args.clean:
        return run_clean(REPO_ROOT)

    if args.doctor:
        return run_doctor(REPO_ROOT, allow_missing_ffmpeg=args.allow_missing_ffmpeg)

    res = run_init(REPO_ROOT)
    print(f"[OK] .env created: {res['created_env']}")
    print(f"[OK] workspace directories: {', '.join(res['workspace_dirs'])}")
    mirrored = res["mirrored"]
    if isinstance(mirrored, list):
        print(f"[OK] .claude/skills mirrored: {', '.join(mirrored)}")
    else:
        print(f"[OK] .claude/skills mirrored: {mirrored}")
    print(f"[OK] pre-commit hook: {res['pre_commit_hook']}")
    print("\nNext step: run 'python3 -B scripts/init_project.py --doctor' to verify Node and FFmpeg toolchains.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
