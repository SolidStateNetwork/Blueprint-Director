#!/usr/bin/env python3
"""Deterministic ffmpeg/ffprobe media helper for the ssn-director v2.1 skill.

Stdlib-only subcommands confined strictly inside --workspace-root:
  init               Create story workspace (standalone or --from-series sequel).
  storyboard-sheet   Build a numbered comic-strip contact sheet JPEG (N=1 or N>=2).
  probe-and-extract  Probe clip, run scdet sub-cut detection, Audio QA, signalstats
                     color-drift guard, 5-frame QA strip, and register clean takes.
  assemble           Resolve clips (or project.json take registry), cache segments,
                     speech-safe Cut-on-Action, color match, sidechain music ducking,
                     film grain, loudnorm, master MP4, and <=14.5 MiB share copy.
  render-end-card    Render deterministic UTF-8 brand end-card PNG with zero AI typos.
  render-captions    Generate Safe-Zone captions.srt/captions.ass (+ optional burn-in).
  validate-prompt    Validate AI video prompt against 7 continuity rules.
  archive-episode    Freeze assets, STORY.md, and cliffhanger into Series Vault.
  list-series        List all archived series in out/series/.
  show-series        Show metadata and frozen asset paths for one archived series.

Security invariants:
- No shell execution, no network calls, no secret access.
- Strict slug allowlist and symlink-safe realpath confinement under --workspace-root.
- Cross-platform workspace root ($SSN_DIRECTOR_WORKSPACE or ./workspace) with safe fd checks.
- Same-filesystem temporary staging with explicit 0770/0660 modes before atomic os.replace.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import stat
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import ssn_director_titles as titles  # noqa: E402
import ssn_series_vault as vault  # noqa: E402

_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_WORKSPACE_ROOT = os.environ.get("SSN_DIRECTOR_WORKSPACE") or str(REPO_ROOT / "workspace")
SLUG_RE = vault.SLUG_RE
ASPECT_DIMS = vault.ASPECT_DIMS
TILE_DIMS: dict[str, tuple[int, int]] = {"9:16": (360, 640), "16:9": (640, 360)}
STRIP_TILE_DIMS: dict[str, tuple[int, int]] = {"9:16": (270, 480), "16:9": (384, 216)}

_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


def _detect_default_font() -> str:
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return ""


def _escape_drawtext_path(font_path: str) -> str:
    return font_path.replace("\\", "/").replace(":", "\\:")


DEFAULT_FONT_PATH = _detect_default_font()
_SCDET_RE = re.compile(
    r"lavfi\.scd\.score:\s*([0-9]+(?:\.[0-9]+)?)\s*,\s*lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)"
)
_TMP_SEQ = 0


def _fail(message: str, code: int = 1) -> None:
    print(json.dumps({"ok": False, "error": message}), file=sys.stderr)
    sys.exit(code)


def _validate_slug(slug: str) -> str:
    return vault._validate_slug(slug)


def _ensure_dir_mode(path: Path, mode: int = 0o770) -> None:
    vault._ensure_dir_mode(path, mode=mode)


def _ensure_story_dirs(ws_root: Path, slug: str) -> dict[str, Path]:
    _validate_slug(slug)
    out_dir = ws_root / "out"
    if not out_dir.exists():
        _ensure_dir_mode(out_dir, 0o770)
    elif out_dir.is_symlink():
        raise ValueError(f"Symlink directory rejected: {out_dir}")
    stories_dir = out_dir / "stories"
    _ensure_dir_mode(stories_dir, 0o770)
    story_dir = stories_dir / slug
    _ensure_dir_mode(story_dir, 0o770)
    if not story_dir.resolve(strict=True).is_relative_to(ws_root):
        raise ValueError(f"Story directory escapes workspace root: {story_dir}")
    qa_dir = story_dir / "qa"
    frames_dir = story_dir / "frames"
    norm_dir = story_dir / "norm"
    for d in (qa_dir, frames_dir, norm_dir):
        _ensure_dir_mode(d, 0o770)
    return {"story": story_dir, "qa": qa_dir, "frames": frames_dir, "norm": norm_dir}


def _next_tmp_path(parent: Path, suffix: str) -> Path:
    global _TMP_SEQ
    _TMP_SEQ += 1
    return parent / f".tmp-{os.getpid()}-{_TMP_SEQ}{suffix}"


def _atomic_write_text(target: Path, content: str, mode: int = 0o660) -> None:
    vault._atomic_write_text(target, content, mode=mode)


def _finalize_tmp_file(tmp: Path, target: Path, mode: int = 0o660) -> None:
    titles._finalize_file(tmp, target, mode=mode)


def _check_no_symlink_components(base: Path, candidate: Path) -> None:
    vault._check_no_symlink_components(base, candidate)


def _confine_out_target(raw_out: str, story_dir: Path, default_name: str) -> Path:
    if not raw_out:
        target = story_dir / default_name
    else:
        p = Path(raw_out)
        cand = p if p.is_absolute() else (story_dir / p)
        resolved_parent = cand.parent.resolve(strict=True)
        if not resolved_parent.is_relative_to(story_dir.resolve(strict=True)):
            raise ValueError("--out must reside inside the story output directory")
        if not cand.name or cand.name in (".", ".."):
            raise ValueError("--out must specify a regular filename")
        target = resolved_parent / cand.name
    if target.is_symlink():
        raise ValueError(f"Symlink output target rejected: {target}")
    return target


def resolve_input_media(raw_path: str, ws_root: Path, wait_seconds: float = 0.0) -> Path:
    """Resolve and confine an input media path strictly inside ws_root."""
    del wait_seconds  # retained for signature compatibility
    if not raw_path or "\x00" in raw_path:
        raise ValueError("Empty or invalid input path")

    p = Path(raw_path)
    if p.is_absolute():
        candidate = p
    elif (ws_root / p).exists() or (ws_root / p).is_symlink():
        candidate = ws_root / p
    else:
        cwd_cand = Path.cwd() / p
        candidate = cwd_cand if (cwd_cand.exists() or cwd_cand.is_symlink()) else (ws_root / p)

    try:
        st = os.lstat(str(candidate))
    except FileNotFoundError:
        raise ValueError(f"Input file not found: {raw_path}")
    if stat.S_ISLNK(st.st_mode):
        raise ValueError(f"Symlink input rejected: {raw_path}")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"Input is not a regular file: {raw_path}")

    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(ws_root):
        raise ValueError(f"Input path escapes workspace root: {raw_path}")
    _check_no_symlink_components(ws_root, resolved)
    fd = os.open(str(resolved), os.O_RDONLY | _O_BINARY | _O_NOFOLLOW | _O_CLOEXEC)
    try:
        st_fd = os.fstat(fd)
        if not stat.S_ISREG(st_fd.st_mode) or st_fd.st_size <= 0:
            raise ValueError(f"Input file is empty or invalid: {raw_path}")
    finally:
        os.close(fd)
    return resolved


def _run_cmd(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    proc = titles._run_ffmpeg(cmd, cwd=cwd)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-600:]
        raise RuntimeError(f"Command {cmd[0]} failed (rc={proc.returncode}): {tail}")
    return proc


def probe_media(path: Path) -> dict[str, Any]:
    proc = _run_cmd([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})
    duration = float(fmt.get("duration") or (v_stream or {}).get("duration") or 0.0)
    width = int(v_stream["width"]) if v_stream and v_stream.get("width") else 0
    height = int(v_stream["height"]) if v_stream and v_stream.get("height") else 0
    return {
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "video_codec": (v_stream or {}).get("codec_name", ""),
        "has_audio": a_stream is not None,
        "audio_codec": (a_stream or {}).get("codec_name", ""),
        "audio_sample_rate": int(a_stream["sample_rate"]) if a_stream and a_stream.get("sample_rate") else 0,
        "audio_channels": int(a_stream["channels"]) if a_stream and a_stream.get("channels") else 0,
        "size_bytes": int(fmt.get("size") or path.stat().st_size),
    }


def parse_scdet_output(stderr_text: str, min_time: float = 0.12) -> list[dict[str, float]]:
    """Parse ffmpeg scdet stderr lines and ignore startup artifacts below min_time."""
    cuts: list[dict[str, float]] = []
    for match in _SCDET_RE.finditer(stderr_text or ""):
        score = float(match.group(1))
        ts = float(match.group(2))
        if ts < min_time:
            continue
        if cuts and abs(ts - cuts[-1]["time"]) < 0.05:
            if score > cuts[-1]["score"]:
                cuts[-1] = {"time": round(ts, 3), "score": round(score, 2)}
            continue
        cuts.append({"time": round(ts, 3), "score": round(score, 2)})
    return cuts


def detect_internal_cuts(video: Path, threshold: float = 14.0) -> list[dict[str, float]]:
    """Detect unwanted internal scene cuts using ffmpeg scdet on stderr."""
    proc = _run_cmd([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
        "-i", str(video), "-vf", f"scdet=t={threshold:.2f}", "-an", "-f", "null", "-",
    ])
    return parse_scdet_output(proc.stderr)


def _check_aspect_mismatch(width: int, height: int, aspect: str) -> str | None:
    if width <= 0 or height <= 0:
        return "missing dimensions"
    tw, th = ASPECT_DIMS[aspect]
    target_ratio = tw / th
    actual_ratio = width / height
    if abs(actual_ratio - target_ratio) / target_ratio > 0.08:
        return f"got {width}x{height} (ratio {actual_ratio:.3f}), expected {aspect} ({target_ratio:.3f})"
    return None


def build_storyboard_plan(
    count: int, aspect: str, has_font: bool, font_path: str = DEFAULT_FONT_PATH
) -> dict[str, Any]:
    if count < 1:
        raise ValueError("storyboard-sheet requires at least 1 image")
    tile_w, tile_h = TILE_DIMS[aspect]
    max_cols = 4 if aspect == "9:16" else 3
    cols = min(max_cols, count)
    rows = math.ceil(count / cols)
    total_cells = cols * rows
    filler_count = total_cells - count
    chains: list[str] = []
    labels: list[str] = []
    for idx in range(count):
        base_flt = (
            f"[{idx}:v]scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
            f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:color=0x101010,setsar=1"
        )
        if has_font:
            label = f"S{idx + 1:02d}"
            base_flt += (
                f",drawtext=fontfile='{_escape_drawtext_path(font_path)}':text='{label}':"
                f"x=14:y=14:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=8"
            )
        chains.append(f"{base_flt}[v{idx}]")
        labels.append(f"[v{idx}]")
    if count == 1:
        chains = [chains[0].replace("[v0]", "[vout]")]
    else:
        for f_idx in range(filler_count):
            in_idx = count + f_idx
            chains.append(f"[{in_idx}:v]setsar=1[v{in_idx}]")
            labels.append(f"[v{in_idx}]")
        layout = "|".join(f"{(i % cols) * tile_w}_{(i // cols) * tile_h}" for i in range(total_cells))
        chains.append(f"{''.join(labels)}xstack=inputs={total_cells}:layout={layout}[vout]")
    return {
        "cols": cols, "rows": rows, "total_cells": total_cells,
        "filler_count": filler_count, "tile_w": tile_w, "tile_h": tile_h,
        "filter_complex": ";".join(chains),
    }


def _story_template(slug: str, aspect: str, shots: int) -> str:
    w, h = ASPECT_DIMS[aspect]
    lines = [
        f"# STORY BIBLE: {slug}",
        "",
        f"- **Aspect Ratio (Locked):** `{aspect}` (`{w}x{h}`)",
        f"- **Planned Shots:** `{shots}` (aim for 5-8s each; single micro-action per shot)",
        "- **Audio Rule:** Native dialogue/SFX only inside generated video clips (`Sound design: ... No background music.`); single instrumental underscore ducked in Stage 6.",
        "",
        "## STYLE_LOCK (Stage 2 & 3 still reference images ONLY; use 6-line Delta-Motion brief in Stage 4)",
        "- Medium / Lens / Lighting / Palette: <fill before Stage 2 with concrete focal length, light direction, and surface texture>",
        "",
        "## CHARACTER_LOCK & LOCATION_LOCK (Stage 2 & 3 still reference images ONLY)",
        "- Character 1: <name, species/age, face, hair, exact wardrobe, signature prop>",
        "- Location 1: <room layout, landmarks, practical lighting, time of day>",
        "",
        "## Master Reference Paths (Stage 2)",
        "- Character 1 Sheet: <verified path under workspace/inbox/ or workspace/media/>",
        "- Location 1 Plate: <verified path under workspace/inbox/ or workspace/media/>",
        "",
        "## Causal Shot Manifest (Therefore / But)",
        "| Shot | Dur (s) | Connector | Micro-Action & Beat | Camera / 180 Axis | Anchor Mode | Visual Bridge |",
        "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |",
    ]
    for i in range(1, shots + 1):
        conn = "HOOK" if i == 1 else "THEREFORE/BUT"
        mode = "Mode A: keyframe_cut" if i == 1 else "Mode A|B"
        lines.append(f"| S{i:02d} | 6 | {conn} | <one action> | <framing + eyeline> | {mode} | <bridge> |")
    return "\n".join(lines) + "\n"


def cmd_init(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    series_data: dict[str, Any] | None = None
    next_ep: int | None = None
    if args.from_series:
        series_data = vault.show_series(ws_root, args.from_series)["series"]
        aspect = series_data["aspect"]
        fps = int(series_data["fps"])
        if args.aspect and args.aspect != aspect:
            raise ValueError(f"Aspect mismatch: series {args.from_series!r} is locked to {aspect}, got {args.aspect}")
        if args.fps is not None and args.fps != fps:
            raise ValueError(f"FPS mismatch: series {args.from_series!r} is locked to {fps}, got {args.fps}")
        next_ep = int(series_data.get("latest_episode", 0)) + 1
    else:
        if args.aspect not in ASPECT_DIMS:
            raise ValueError("--aspect (9:16 or 16:9) is required when --from-series is omitted")
        aspect = args.aspect
        fps = args.fps if args.fps is not None else 30

    dirs = _ensure_story_dirs(ws_root, args.slug)
    width, height = ASPECT_DIMS[aspect]
    proj_path = dirs["story"] / "project.json"
    story_path = dirs["story"] / "STORY.md"
    project: dict[str, Any] = {
        "slug": args.slug, "aspect": aspect, "width": width, "height": height,
        "fps": fps, "shots": args.shots, "approved_shots": {}, "take_history": {},
    }
    if args.from_series:
        project["series_slug"] = args.from_series
        project["episode"] = next_ep
    _atomic_write_text(proj_path, json.dumps(project, indent=2) + "\n", mode=0o660)
    if not story_path.exists():
        content = (
            vault.build_sequel_story_template(args.slug, series_data, args.shots)
            if series_data is not None
            else _story_template(args.slug, aspect, args.shots)
        )
        _atomic_write_text(story_path, content, mode=0o660)
    out: dict[str, Any] = {
        "ok": True, "story_dir": str(dirs["story"]), "project_json": str(proj_path),
        "story_md": str(story_path), "aspect": aspect, "width": width, "height": height, "fps": fps,
    }
    if args.from_series:
        out["series_slug"] = args.from_series
        out["episode"] = next_ep
        out["latest_last_frame"] = series_data.get("latest_last_frame", "") if series_data else ""
    return out


def cmd_storyboard_sheet(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    dirs = _ensure_story_dirs(ws_root, args.slug)
    resolved_imgs = [resolve_input_media(p, ws_root) for p in args.images]
    warnings: list[str] = []
    for idx, img in enumerate(resolved_imgs, start=1):
        meta = probe_media(img)
        mismatch = _check_aspect_mismatch(meta["width"], meta["height"], args.aspect)
        if mismatch:
            warnings.append(f"S{idx:02d}: {mismatch}")
    has_font = bool(DEFAULT_FONT_PATH) and Path(DEFAULT_FONT_PATH).is_file()
    plan = build_storyboard_plan(len(resolved_imgs), args.aspect, has_font)
    out_target = _confine_out_target(args.out, dirs["story"], "storyboard_sheet.jpg")
    tmp = _next_tmp_path(out_target.parent, ".jpg")
    cmd = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error"]
    for img in resolved_imgs:
        cmd.extend(["-i", str(img)])
    for _ in range(plan["filler_count"]):
        cmd.extend(["-f", "lavfi", "-i", f"color=c=0x101010:s={plan['tile_w']}x{plan['tile_h']}:d=1"])
    cmd.extend(["-filter_complex", plan["filter_complex"], "-map", "[vout]", "-frames:v", "1", "-q:v", "2", str(tmp)])
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp, out_target, mode=0o660)
    finally:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink(missing_ok=True)
    return {
        "ok": True, "output": str(out_target), "count": len(resolved_imgs),
        "cols": plan["cols"], "rows": plan["rows"], "font_used": has_font, "aspect_warnings": warnings,
    }


def _extract_frame(video: Path, ts: float, out_target: Path, ext: str, extra: list[str]) -> None:
    tmp = _next_tmp_path(out_target.parent, ext)
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{ts:.3f}", "-i", str(video), "-frames:v", "1", *extra, str(tmp),
    ]
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp, out_target, mode=0o660)
    finally:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink(missing_ok=True)


def _render_qa_strip(frames: list[tuple[str, Path]], out_target: Path, aspect: str) -> None:
    tile_w, tile_h = STRIP_TILE_DIMS[aspect]
    has_font = bool(DEFAULT_FONT_PATH) and Path(DEFAULT_FONT_PATH).is_file()
    chains: list[str] = []
    labels: list[str] = []
    for idx, (lbl, _path) in enumerate(frames):
        flt = (
            f"[{idx}:v]scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
            f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:color=0x101010,setsar=1"
        )
        if has_font:
            safe_lbl = lbl.replace("%", "\\%")
            flt += (
                f",drawtext=fontfile='{_escape_drawtext_path(DEFAULT_FONT_PATH)}':text='{safe_lbl}':"
                f"x=10:y=10:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=6"
            )
        chains.append(f"{flt}[s{idx}]")
        labels.append(f"[s{idx}]")
    layout = "|".join(f"{i * tile_w}_0" for i in range(len(frames)))
    chains.append(f"{''.join(labels)}xstack=inputs={len(frames)}:layout={layout}[vout]")
    tmp = _next_tmp_path(out_target.parent, ".jpg")
    cmd = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error"]
    for _lbl, p in frames:
        cmd.extend(["-i", str(p)])
    cmd.extend(["-filter_complex", ";".join(chains), "-map", "[vout]", "-frames:v", "1", "-q:v", "2", str(tmp)])
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp, out_target, mode=0o660)
    finally:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink(missing_ok=True)


def _infer_strip_aspect(explicit: str, story_dir: Path, meta: dict[str, Any]) -> str:
    if explicit in ASPECT_DIMS:
        return explicit
    proj_file = story_dir / "project.json"
    if proj_file.is_file() and not proj_file.is_symlink():
        try:
            aspect = json.loads(proj_file.read_text(encoding="utf-8")).get("aspect", "")
            if aspect in ASPECT_DIMS:
                return aspect
        except (OSError, ValueError):
            pass
    return "9:16" if meta["height"] >= meta["width"] else "16:9"


def cmd_probe_and_extract(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    if args.shot < 1 or args.shot > 99:
        raise ValueError("--shot must be between 1 and 99")
    dirs = _ensure_story_dirs(ws_root, args.slug)
    video = resolve_input_media(args.video, ws_root)
    meta = probe_media(video)
    dur = max(0.2, meta["duration"])
    tag = f"shot{args.shot:02d}"
    start_jpg = dirs["qa"] / f"{tag}_start.jpg"
    q1_jpg = dirs["qa"] / f"{tag}_q1.jpg"
    mid_jpg = dirs["qa"] / f"{tag}_mid.jpg"
    q3_jpg = dirs["qa"] / f"{tag}_q3.jpg"
    end_jpg = dirs["qa"] / f"{tag}_end.jpg"
    strip_jpg = dirs["qa"] / f"{tag}_strip.jpg"
    last_png = dirs["frames"] / f"{tag}_last_frame.png"

    _extract_frame(video, min(0.15, dur * 0.08), start_jpg, ".jpg", ["-q:v", "2"])
    _extract_frame(video, dur * 0.25, q1_jpg, ".jpg", ["-q:v", "2"])
    _extract_frame(video, dur * 0.50, mid_jpg, ".jpg", ["-q:v", "2"])
    _extract_frame(video, dur * 0.75, q3_jpg, ".jpg", ["-q:v", "2"])
    _extract_frame(video, max(0.0, dur - 0.20), end_jpg, ".jpg", ["-q:v", "2"])
    _extract_frame(video, max(0.0, dur - 0.15), last_png, ".png", [])

    strip_aspect = _infer_strip_aspect(args.aspect, dirs["story"], meta)
    _render_qa_strip(
        [("0%", start_jpg), ("25%", q1_jpg), ("50%", mid_jpg), ("75%", q3_jpg), ("95%", end_jpg)],
        strip_jpg, strip_aspect,
    )

    internal_cuts = detect_internal_cuts(video, threshold=args.scdet_threshold)
    unwanted_subcut = len(internal_cuts) > args.max_internal_cuts
    audio_qa = titles.probe_audio_levels(video, meta["has_audio"])

    start_color = titles.probe_frame_color_stats(start_jpg)
    end_color = titles.probe_frame_color_stats(end_jpg)
    color_drift_detected = False
    color_drift: dict[str, float] | None = None

    warnings: list[str] = []
    if args.aspect:
        mismatch = _check_aspect_mismatch(meta["width"], meta["height"], args.aspect)
        if mismatch:
            warnings.append(mismatch)

    qa_warnings: list[str] = []
    if unwanted_subcut:
        times = ", ".join(f"{c['time']:.2f}s (score {c['score']:.1f})" for c in internal_cuts)
        qa_warnings.append(f"Detected {len(internal_cuts)} unwanted internal scene cut(s) via scdet: {times}. Re-roll this clip.")
    if args.expect_speech and audio_qa["is_silent"]:
        qa_warnings.append(f"Expected speech but audio track is silent (mean {audio_qa['mean_db']} dB, has_audio={meta['has_audio']}).")
    if audio_qa["is_clipping"]:
        qa_warnings.append(f"Audio clipping detected (max {audio_qa['max_db']} dB, mean {audio_qa['mean_db']} dB).")
    if args.ref_image:
        ref_path = resolve_input_media(args.ref_image, ws_root)
        ref_color = titles.probe_frame_color_stats(ref_path)
        luma_d = round(abs(start_color["yavg"] - ref_color["yavg"]), 2)
        sat_d = round(abs(start_color["satavg"] - ref_color["satavg"]), 2)
        color_drift = {"luma_diff": luma_d, "sat_diff": sat_d, "ref_yavg": ref_color["yavg"], "ref_satavg": ref_color["satavg"]}
        if luma_d > 28.0 or sat_d > 22.0:
            color_drift_detected = True
            qa_warnings.append(
                f"Color drift vs reference image (luma diff {luma_d}, sat diff {sat_d}); consider --color-match or re-rolling."
            )

    take_registered = False
    if (
        not args.no_register_take
        and not unwanted_subcut
        and not warnings
        and not (args.expect_speech and audio_qa["is_silent"])
    ):
        proj_json = dirs["story"] / "project.json"
        titles.register_shot_take(proj_json, args.shot, {
            "shot": args.shot,
            "video": str(video),
            "duration": meta["duration"],
            "has_audio": meta["has_audio"],
            "fingerprint": titles.fast_file_fingerprint(video),
            "mean_db": audio_qa["mean_db"],
            "yavg": start_color["yavg"],
            "satavg": start_color["satavg"],
            "last_frame_png": str(last_png),
        })
        take_registered = True

    return {
        "ok": True, "shot": args.shot, "video": str(video), "probe": meta,
        "aspect_warnings": warnings, "qa_warnings": qa_warnings,
        "qa_start": str(start_jpg), "qa_q1": str(q1_jpg), "qa_mid": str(mid_jpg),
        "qa_q3": str(q3_jpg), "qa_end": str(end_jpg), "qa_strip": str(strip_jpg),
        "last_frame_png": str(last_png),
        "internal_cuts": internal_cuts, "internal_cuts_count": len(internal_cuts),
        "unwanted_subcut_detected": unwanted_subcut,
        "audio_levels": audio_qa,
        "color_stats": {"start": start_color, "end": end_color, "drift": color_drift},
        "color_drift_detected": color_drift_detected,
        "take_registered": take_registered,
    }


def _normalize_video_seg(
    src: Path, dst: Path, width: int, height: int, fps: int, meta: dict[str, Any],
    *, trim_head: float = 0.0, trim_tail: float = 0.0, audio_fade_ms: int = 80,
    speech_guard: bool = True, speech_guard_db: float = -28.0, eq_filter: str = "",
) -> dict[str, Any]:
    raw_dur = max(0.2, meta["duration"])
    eff_head, eff_tail = 0.0, 0.0
    head_guarded, tail_guarded = False, False
    if (trim_head > 0.0 or trim_tail > 0.0) and raw_dur >= (trim_head + trim_tail + 1.5):
        eff_head, eff_tail = trim_head, trim_tail
        if speech_guard and meta["has_audio"]:
            if eff_head > 0.0:
                if titles.measure_window_max_db(src, True, 0.0, eff_head + 0.05) >= speech_guard_db:
                    eff_head = 0.0
                    head_guarded = True
            if eff_tail > 0.0:
                if titles.measure_window_max_db(src, True, max(0.0, raw_dur - eff_tail - 0.05), eff_tail + 0.05) >= speech_guard_db:
                    eff_tail = 0.0
                    tail_guarded = True
    trimmed = eff_head > 0.0 or eff_tail > 0.0
    dur = max(0.2, raw_dur - eff_head - eff_tail)
    fade_d = min(max(0.01, audio_fade_ms / 1000.0), max(0.01, dur / 4.0))
    fade_out_st = max(fade_d, dur - fade_d)
    vf_parts = []
    if trimmed:
        vf_parts.append(f"trim=start={eff_head:.3f}:duration={dur:.3f},setpts=PTS-STARTPTS")
    vf_parts.append(
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps}"
    )
    if eq_filter:
        vf_parts.append(eq_filter)
    vf_parts.append("format=yuv420p")
    vf = ",".join(vf_parts)

    cmd = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
    if meta["has_audio"]:
        af_trim = f"atrim=start={eff_head:.3f}:duration={dur:.3f},asetpts=PTS-STARTPTS," if trimmed else ""
        af = (
            f"aformat=sample_rates=48000:channel_layouts=stereo,{af_trim}"
            f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade_d:.3f}:curve=qsin,"
            f"afade=t=out:st={fade_out_st:.3f}:d={fade_d:.3f}:curve=qsin"
        )
        cmd.extend(["-vf", vf, "-af", af, "-map", "0:v:0", "-map", "0:a:0"])
    else:
        cmd.extend([
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf", vf, "-filter:a", f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS",
            "-map", "0:v:0", "-map", "1:a:0",
        ])
    tmp = _next_tmp_path(dst.parent, ".mp4")
    cmd.extend([
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-g", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-t", f"{dur:.3f}", str(tmp),
    ])
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp, dst, mode=0o660)
    finally:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink(missing_ok=True)
    return {
        "duration": round(dur, 3), "trim_head": round(eff_head, 3), "trim_tail": round(eff_tail, 3),
        "was_trimmed": trimmed, "head_guarded": head_guarded, "tail_guarded": tail_guarded,
    }


def _normalize_end_card(src: Path, dst: Path, width: int, height: int, fps: int, seconds: float) -> float:
    dur = max(0.5, seconds)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps},format=yuv420p"
    )
    tmp = _next_tmp_path(dst.parent, ".mp4")
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-loop", "1", "-t", f"{dur:.3f}", "-i", str(src),
        "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-vf", vf, "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-g", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", f"{dur:.3f}", str(tmp),
    ]
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp, dst, mode=0o660)
    finally:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink(missing_ok=True)
    return dur


def cmd_render_end_card(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    dirs = _ensure_story_dirs(ws_root, args.slug)
    out_target = _confine_out_target(args.out, dirs["story"], "end_card.png")
    return titles.render_end_card(
        dirs["story"], args.aspect,
        headline=args.headline, subheadline=args.subheadline, cta=args.cta,
        bg_color=args.bg_color, accent_color=args.accent_color, text_color=args.text_color,
        out_path=out_target,
    )


def _load_caption_entries(args: argparse.Namespace, ws_root: Path) -> list[dict[str, Any]]:
    if args.captions_file:
        p = resolve_input_media(args.captions_file, ws_root, wait_seconds=0.5)
        return json.loads(p.read_text(encoding="utf-8"))
    if args.captions_json:
        return json.loads(args.captions_json)
    raise ValueError("Provide --captions-file or --captions-json")


def cmd_render_captions(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    dirs = _ensure_story_dirs(ws_root, args.slug)
    entries = _load_caption_entries(args, ws_root)
    tl_file = dirs["norm"] / "timeline.json"
    timeline = json.loads(tl_file.read_text(encoding="utf-8")) if tl_file.is_file() and not tl_file.is_symlink() else None
    res = titles.render_captions_files(dirs["story"], args.aspect, entries, timeline=timeline)
    if args.burn_into:
        src_vid = resolve_input_media(args.burn_into, ws_root, wait_seconds=0.5)
        src_meta = probe_media(src_vid)
        out_vid = _confine_out_target(args.out, dirs["story"], "final_captioned.mp4")
        titles.burn_in_captions(src_vid, Path(res["ass_path"]), out_vid, duration=max(1.0, src_meta["duration"]))
        res["captioned_video"] = str(out_vid)
    return res


def cmd_assemble(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    if args.trim_head < 0.0 or args.trim_tail < 0.0:
        raise ValueError("--trim-head and --trim-tail must be non-negative")
    trim_head, trim_tail = args.trim_head, args.trim_tail
    if args.cut_on_action and trim_head == 0.0 and trim_tail == 0.0:
        trim_head, trim_tail = 0.10, 0.15

    dirs = _ensure_story_dirs(ws_root, args.slug)
    width, height = ASPECT_DIMS[args.aspect]
    raw_clips = list(args.clips) if args.clips else titles.resolve_registered_clips(
        dirs["story"] / "project.json", allow_partial=args.allow_partial_shots
    )
    clips = [resolve_input_media(c, ws_root) for c in raw_clips]
    music = resolve_input_media(args.music, ws_root) if args.music else None
    voiceover = resolve_input_media(args.voiceover, ws_root) if args.voiceover else None
    end_card = resolve_input_media(args.end_card, ws_root) if args.end_card else None

    eq_filters = [""] * len(clips)
    if args.color_match and len(clips) >= 2:
        stats_list: list[dict[str, float]] = []
        for idx, clip in enumerate(clips, start=1):
            tmp_f = dirs["qa"] / f".cm_probe_{idx:02d}.jpg"
            _extract_frame(clip, 0.15, tmp_f, ".jpg", ["-q:v", "3"])
            try:
                stats_list.append(titles.probe_frame_color_stats(tmp_f))
            finally:
                tmp_f.unlink(missing_ok=True)
        target_y = statistics.median(s["yavg"] for s in stats_list)
        target_s = statistics.median(s["satavg"] for s in stats_list)
        eq_filters = [
            titles.compute_color_match_eq(s["yavg"], s["satavg"], target_y, target_s) for s in stats_list
        ]

    segments: list[Path] = []
    timeline: list[dict[str, Any]] = []
    total_dur = 0.0
    trimmed_count, speech_guarded_count, cached_segments = 0, 0, 0
    speech_guard = not args.no_speech_guard

    for idx, clip in enumerate(clips, start=1):
        meta = probe_media(clip)
        seg_path = dirs["norm"] / f"seg_{idx:02d}.mp4"
        meta_path = dirs["norm"] / f"seg_{idx:02d}.meta.json"
        fp = titles.fast_file_fingerprint(clip)
        cache_key = [
            fp, width, height, args.fps, round(trim_head, 3), round(trim_tail, 3),
            speech_guard, round(args.speech_guard_db, 2), args.audio_fade_ms, eq_filters[idx - 1],
        ]
        cached = titles.check_segment_cache(seg_path, meta_path, cache_key)
        if cached is not None:
            seg_info = cached
            cached_segments += 1
        else:
            seg_info = _normalize_video_seg(
                clip, seg_path, width, height, args.fps, meta,
                trim_head=trim_head, trim_tail=trim_tail, audio_fade_ms=args.audio_fade_ms,
                speech_guard=speech_guard, speech_guard_db=args.speech_guard_db,
                eq_filter=eq_filters[idx - 1],
            )
            seg_info["cache_key"] = cache_key
            titles.write_segment_cache(meta_path, seg_info)

        seg_dur = float(seg_info["duration"])
        timeline.append({"shot": idx, "start": round(total_dur, 3), "end": round(total_dur + seg_dur, 3), "duration": round(seg_dur, 3)})
        total_dur += seg_dur
        if seg_info.get("was_trimmed"):
            trimmed_count += 1
        if seg_info.get("head_guarded") or seg_info.get("tail_guarded"):
            speech_guarded_count += 1
        segments.append(seg_path)

    if end_card:
        card_seg = dirs["norm"] / "seg_endcard.mp4"
        card_dur = _normalize_end_card(end_card, card_seg, width, height, args.fps, args.end_card_seconds)
        timeline.append({"shot": 0, "kind": "end_card", "start": round(total_dur, 3), "end": round(total_dur + card_dur, 3), "duration": round(card_dur, 3)})
        total_dur += card_dur
        segments.append(card_seg)

    _atomic_write_text(dirs["norm"] / "timeline.json", json.dumps(timeline, indent=2) + "\n", mode=0o660)
    concat_txt = dirs["norm"] / "concat.txt"
    _atomic_write_text(concat_txt, "\n".join("file '" + str(s).replace("'", "'\\''") + "'" for s in segments) + "\n", mode=0o660)

    final_out = dirs["story"] / "final_story.mp4"
    tmp_out = _next_tmp_path(dirs["story"], ".mp4")
    cmd = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
    filter_parts: list[str] = []
    v_map = "0:v:0"
    if args.film_grain:
        filter_parts.append("[0:v]unsharp=3:3:0.35:3:3:0.0,noise=alls=3:allf=t+u,format=yuv420p[vout]")
        v_map = "[vout]"

    filter_parts.append("[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a_base]")
    next_idx = 1
    vo_tag = ""
    mus_idx = None
    if music:
        cmd.extend(["-stream_loop", "-1", "-i", str(music)])
        mus_idx = next_idx
        next_idx += 1
    if voiceover:
        cmd.extend(["-i", str(voiceover)])
        filter_parts.append(
            f"[{next_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad=whole_dur={total_dur:.3f},atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS[a_vo]"
        )
        vo_tag = "[a_vo]"

    ducking_applied = False
    if mus_idx is not None and args.duck_music:
        fade_in = min(0.4, total_dur * 0.2)
        fade_out = min(1.2, total_dur * 0.3)
        fade_out_st = max(fade_in, total_dur - fade_out)
        if vo_tag:
            filter_parts.append(f"[a_base]{vo_tag}amix=inputs=2:duration=first:dropout_transition=0:normalize=0,asplit=2[a_fg_mix][a_fg_sc]")
        else:
            filter_parts.append("[a_base]asplit=2[a_fg_mix][a_fg_sc]")
        filter_parts.append(
            f"[{mus_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume={args.music_unducked_db:.2f}dB,"
            f"afade=t=in:st=0:d={fade_in:.3f},afade=t=out:st={fade_out_st:.3f}:d={fade_out:.3f}[a_mus_raw]"
        )
        filter_parts.append("[a_mus_raw][a_fg_sc]sidechaincompress=threshold=0.025:ratio=6:attack=60:release=550:level_sc=1[a_mus]")
        filter_parts.append("[a_fg_mix][a_mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        ducking_applied = True
    elif mus_idx is not None:
        fade_in = min(0.4, total_dur * 0.2)
        fade_out = min(1.2, total_dur * 0.3)
        fade_out_st = max(fade_in, total_dur - fade_out)
        filter_parts.append(
            f"[{mus_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,volume={args.music_db:.2f}dB,"
            f"afade=t=in:st=0:d={fade_in:.3f},afade=t=out:st={fade_out_st:.3f}:d={fade_out:.3f}[a_mus]"
        )
        mix_ins = ["[a_base]", "[a_mus]"] + ([vo_tag] if vo_tag else [])
        filter_parts.append(f"{''.join(mix_ins)}amix=inputs={len(mix_ins)}:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    elif vo_tag:
        filter_parts.append(f"[a_base]{vo_tag}amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    else:
        filter_parts.append("[a_base]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    target_total_kbps = int((args.max_mb * 8192.0 * 0.92) / max(1.0, total_dur))
    video_kbps = max(2200 if args.film_grain else 1500, min(8000, target_total_kbps - 160))
    cmd.extend([
        "-filter_complex", ";".join(filter_parts), "-map", v_map, "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-b:v", f"{video_kbps}k", "-maxrate", f"{int(video_kbps * 1.25)}k", "-bufsize", f"{video_kbps * 2}k",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(tmp_out),
    ])
    try:
        _run_cmd(cmd)
        _finalize_tmp_file(tmp_out, final_out, mode=0o660)
    finally:
        if tmp_out.exists() or tmp_out.is_symlink():
            tmp_out.unlink(missing_ok=True)

    meta = probe_media(final_out)
    share_info: dict[str, Any] | None = None
    if args.share_copy:
        share_info = titles.export_share_copy(
            final_out, dirs["story"] / "final_share.mp4",
            duration=meta["duration"], aspect=args.aspect, max_mb=args.share_max_mb,
        )

    captioned_out = ""
    if args.captions_file:
        cap_file = resolve_input_media(args.captions_file, ws_root, wait_seconds=0.5)
        cap_entries = json.loads(cap_file.read_text(encoding="utf-8"))
        cap_res = titles.render_captions_files(dirs["story"], args.aspect, cap_entries, timeline=timeline)
        if args.burn_captions:
            cap_mp4 = dirs["story"] / "final_captioned.mp4"
            titles.burn_in_captions(final_out, Path(cap_res["ass_path"]), cap_mp4, duration=meta["duration"])
            captioned_out = str(cap_mp4)
    elif args.burn_captions and (dirs["story"] / "captions.ass").is_file():
        cap_mp4 = dirs["story"] / "final_captioned.mp4"
        titles.burn_in_captions(final_out, dirs["story"] / "captions.ass", cap_mp4, duration=meta["duration"])
        captioned_out = str(cap_mp4)

    return {
        "ok": True, "output": str(final_out), "segments": len(segments),
        "used_take_registry": len(args.clips) == 0,
        "cached_segments": cached_segments,
        "cut_on_action_trimmed_segments": trimmed_count,
        "speech_guarded_segments": speech_guarded_count,
        "color_match_applied": bool(args.color_match and any(eq_filters)),
        "ducking_applied": ducking_applied,
        "film_grain_applied": bool(args.film_grain),
        "duration": meta["duration"], "width": meta["width"], "height": meta["height"],
        "video_codec": meta["video_codec"], "has_audio": meta["has_audio"],
        "audio_codec": meta["audio_codec"], "audio_sample_rate": meta["audio_sample_rate"],
        "audio_channels": meta["audio_channels"],
        "size_mb": round(meta["size_bytes"] / (1024.0 * 1024.0), 2),
        "share_copy": share_info,
        "captioned_output": captioned_out,
        "music_applied": music is not None, "voiceover_applied": voiceover is not None,
        "end_card_applied": end_card is not None,
    }


def cmd_validate_prompt(args: argparse.Namespace, ws_root: Path | None) -> dict[str, Any]:
    if args.prompt_file:
        assert ws_root is not None
        p_file = resolve_input_media(args.prompt_file, ws_root, wait_seconds=0.5)
        prompt_text = p_file.read_text(encoding="utf-8")
    else:
        prompt_text = args.prompt
    return vault.validate_video_prompt(prompt_text, mode=args.mode)


def cmd_archive_episode(args: argparse.Namespace, ws_root: Path) -> dict[str, Any]:
    return vault.archive_episode(
        ws_root, resolve_input_media,
        series_slug=args.series, story_slug=args.story_slug, title=args.title,
        episode=args.episode, summary=args.summary, cliffhanger=args.cliffhanger,
        characters=args.characters, locations=args.locations, props=args.props,
        music_theme=args.music_theme, last_frame=args.last_frame,
        include_final_video=args.include_final_video,
    )


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--workspace-root", dest="workspace_root_sub", default=None)

    parser = argparse.ArgumentParser(description="ssn-director v2.1 portable media helper")
    parser.add_argument("--workspace-root", default=DEFAULT_WORKSPACE_ROOT)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", parents=[common])
    p_init.add_argument("--slug", required=True)
    p_init.add_argument("--aspect", choices=["", "9:16", "16:9"], default="")
    p_init.add_argument("--fps", type=int, default=None)
    p_init.add_argument("--shots", type=int, default=8)
    p_init.add_argument("--from-series", default="")

    p_sb = sub.add_parser("storyboard-sheet", parents=[common])
    p_sb.add_argument("--slug", required=True)
    p_sb.add_argument("--aspect", required=True, choices=sorted(ASPECT_DIMS))
    p_sb.add_argument("--images", nargs="+", required=True)
    p_sb.add_argument("--out", default="")

    p_pe = sub.add_parser("probe-and-extract", parents=[common])
    p_pe.add_argument("--slug", required=True)
    p_pe.add_argument("--shot", type=int, required=True)
    p_pe.add_argument("--video", required=True)
    p_pe.add_argument("--aspect", choices=sorted(ASPECT_DIMS), default="")
    p_pe.add_argument("--scdet-threshold", type=float, default=14.0)
    p_pe.add_argument("--max-internal-cuts", type=int, default=0)
    p_pe.add_argument("--expect-speech", action="store_true")
    p_pe.add_argument("--ref-image", default="")
    p_pe.add_argument("--no-register-take", action="store_true")

    p_ec = sub.add_parser("render-end-card", parents=[common])
    p_ec.add_argument("--slug", required=True)
    p_ec.add_argument("--aspect", required=True, choices=sorted(ASPECT_DIMS))
    p_ec.add_argument("--headline", required=True)
    p_ec.add_argument("--subheadline", default="")
    p_ec.add_argument("--cta", default=os.environ.get("SSN_DIRECTOR_DEFAULT_CTA", ""))
    p_ec.add_argument("--bg-color", default="#0E1013")
    p_ec.add_argument("--accent-color", default="#C9410C")
    p_ec.add_argument("--text-color", default="#F9F9F8")
    p_ec.add_argument("--out", default="")

    p_cp = sub.add_parser("render-captions", parents=[common])
    p_cp.add_argument("--slug", required=True)
    p_cp.add_argument("--aspect", required=True, choices=sorted(ASPECT_DIMS))
    p_cp.add_argument("--captions-json", default="")
    p_cp.add_argument("--captions-file", default="")
    p_cp.add_argument("--burn-into", default="")
    p_cp.add_argument("--out", default="")

    p_as = sub.add_parser("assemble", parents=[common])
    p_as.add_argument("--slug", required=True)
    p_as.add_argument("--aspect", required=True, choices=sorted(ASPECT_DIMS))
    p_as.add_argument("--clips", nargs="*", default=[])
    p_as.add_argument("--allow-partial-shots", action="store_true")
    p_as.add_argument("--music", default="")
    p_as.add_argument("--music-db", type=float, default=-14.0)
    p_as.add_argument("--music-unducked-db", type=float, default=-8.5)
    p_as.add_argument("--duck-music", dest="duck_music", action="store_true", default=True)
    p_as.add_argument("--no-duck-music", dest="duck_music", action="store_false")
    p_as.add_argument("--voiceover", default="")
    p_as.add_argument("--end-card", default="")
    p_as.add_argument("--end-card-seconds", type=float, default=2.5)
    p_as.add_argument("--trim-head", type=float, default=0.0)
    p_as.add_argument("--trim-tail", type=float, default=0.0)
    p_as.add_argument("--cut-on-action", action="store_true")
    p_as.add_argument("--audio-fade-ms", type=int, default=80)
    p_as.add_argument("--speech-guard-db", type=float, default=-28.0)
    p_as.add_argument("--no-speech-guard", action="store_true")
    p_as.add_argument("--color-match", action="store_true")
    p_as.add_argument("--film-grain", action="store_true")
    p_as.add_argument("--share-copy", dest="share_copy", action="store_true", default=True)
    p_as.add_argument("--no-share-copy", dest="share_copy", action="store_false")
    p_as.add_argument("--share-max-mb", type=float, default=14.5)
    p_as.add_argument("--whatsapp-copy", dest="share_copy", action="store_true", help=argparse.SUPPRESS)
    p_as.add_argument("--no-whatsapp-copy", dest="share_copy", action="store_false", help=argparse.SUPPRESS)
    p_as.add_argument("--whatsapp-max-mb", dest="share_max_mb", type=float, help=argparse.SUPPRESS)
    p_as.add_argument("--captions-file", default="")
    p_as.add_argument("--burn-captions", action="store_true")
    p_as.add_argument("--fps", type=int, default=30)
    p_as.add_argument("--max-mb", type=float, default=58.0)

    p_vp = sub.add_parser("validate-prompt", parents=[common])
    p_vp.add_argument("--prompt", default="")
    p_vp.add_argument("--prompt-file", default="")
    p_vp.add_argument("--mode", choices=list(vault.ALLOWED_MODES), default="i2v")

    p_ar = sub.add_parser("archive-episode", parents=[common])
    p_ar.add_argument("--series", required=True)
    p_ar.add_argument("--story-slug", required=True)
    p_ar.add_argument("--title", default="")
    p_ar.add_argument("--episode", type=int, default=None)
    p_ar.add_argument("--summary", default="")
    p_ar.add_argument("--cliffhanger", default="")
    p_ar.add_argument("--characters", nargs="*", default=[])
    p_ar.add_argument("--locations", nargs="*", default=[])
    p_ar.add_argument("--props", nargs="*", default=[])
    p_ar.add_argument("--music-theme", default="")
    p_ar.add_argument("--last-frame", default="")
    p_ar.add_argument("--include-final-video", action="store_true")

    sub.add_parser("list-series", parents=[common])

    p_ss = sub.add_parser("show-series", parents=[common])
    p_ss.add_argument("--series", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    raw_ws_root = args.workspace_root_sub or args.workspace_root
    try:
        if args.command == "validate-prompt" and not args.prompt_file:
            result = cmd_validate_prompt(args, None)
        else:
            ws_cand = Path(raw_ws_root)
            if (
                not ws_cand.exists()
                and args.workspace_root_sub is None
                and args.workspace_root == DEFAULT_WORKSPACE_ROOT
                and ws_cand.parent.is_dir()
                and not ws_cand.parent.is_symlink()
            ):
                ws_cand.mkdir(mode=0o770, exist_ok=True)
            ws_root = ws_cand.resolve(strict=True)
            if not ws_root.is_dir():
                raise ValueError(f"Workspace root is not a directory: {raw_ws_root}")
            if args.command == "validate-prompt":
                result = cmd_validate_prompt(args, ws_root)
            elif args.command == "list-series":
                result = vault.list_series(ws_root)
            elif args.command == "show-series":
                result = vault.show_series(ws_root, args.series)
            else:
                dispatch = {
                    "init": cmd_init,
                    "storyboard-sheet": cmd_storyboard_sheet,
                    "probe-and-extract": cmd_probe_and_extract,
                    "render-end-card": cmd_render_end_card,
                    "render-captions": cmd_render_captions,
                    "assemble": cmd_assemble,
                    "archive-episode": cmd_archive_episode,
                }
                result = dispatch[args.command](args, ws_root)
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok", True) else 2
    except Exception as exc:
        _fail(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
