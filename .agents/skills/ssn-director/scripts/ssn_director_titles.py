#!/usr/bin/env python3
"""Audio QA, color-drift guard, take registry, typography, and dual-export helper for ssn-director.

Pure Python 3.12 stdlib + ffmpeg/ffprobe helper imported by ssn_director_media.py.

Security invariants:
- No shell execution, no network calls, no secret access.
- Every ffmpeg invocation passes -nostdin and parses metadata from stderr directly.
- Subtitles and end-cards run ffmpeg with cwd=ass_path.parent and ass=filename=<basename>
  so paths with colons, brackets, or quotes never break filtergraph parsing.
- Staged temporary files inherit workspace POSIX default ACLs via explicit chmod 0o660.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import ssn_series_vault as vault

sys.dont_write_bytecode = True

_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)

_N_SAMPLES_RE = re.compile(r"n_samples:\s*(\d+)")
_MEAN_VOL_RE = re.compile(r"mean_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB")
_MAX_VOL_RE = re.compile(r"max_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB")
_YAVG_RE = re.compile(r"lavfi\.signalstats\.YAVG=([0-9]+(?:\.[0-9]+)?)")
_SATAVG_RE = re.compile(r"lavfi\.signalstats\.SATAVG=([0-9]+(?:\.[0-9]+)?)")
_HEX_COLOR_RE = re.compile(r"^#?([0-9A-Fa-f]{6})$")
_TMP_SEQ = 0


def _next_tmp_path(parent: Path, suffix: str) -> Path:
    global _TMP_SEQ
    _TMP_SEQ += 1
    return parent / f".tmp-t-{os.getpid()}-{_TMP_SEQ}{suffix}"


def _run_ffmpeg(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )


def _finalize_file(tmp: Path, target: Path, mode: int = 0o660) -> None:
    if not tmp.is_file() or tmp.is_symlink():
        raise RuntimeError(f"Expected staged output file missing: {tmp.name}")
    os.chmod(str(tmp), mode)
    os.replace(str(tmp), str(target))


def parse_volumedetect_output(stderr_text: str) -> dict[str, Any]:
    """Parse ffmpeg volumedetect stderr; default to -91.0 dBFS when n_samples is 0."""
    text = stderr_text or ""
    ns_m = _N_SAMPLES_RE.findall(text)
    n_samples = int(ns_m[-1]) if ns_m else 0
    mean_m = _MEAN_VOL_RE.findall(text)
    max_m = _MAX_VOL_RE.findall(text)
    if n_samples == 0 or not mean_m or not max_m:
        mean_db = -91.0
        max_db = -91.0
    else:
        mean_db = float(mean_m[-1])
        max_db = float(max_m[-1])
    return {
        "n_samples": n_samples,
        "mean_db": round(mean_db, 2),
        "max_db": round(max_db, 2),
        "is_silent": mean_db <= -48.0,
        "is_clipping": max_db >= -0.1 and mean_db > -12.0,
    }


def probe_audio_levels(video: Path, has_audio: bool) -> dict[str, Any]:
    """Measure clip-wide mean/max audio level, short-circuiting on audio-less clips."""
    if not has_audio:
        return {
            "n_samples": 0,
            "mean_db": -91.0,
            "max_db": -91.0,
            "is_silent": True,
            "is_clipping": False,
        }
    proc = _run_ffmpeg([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
        "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-",
    ])
    if proc.returncode != 0:
        return {
            "n_samples": 0,
            "mean_db": -91.0,
            "max_db": -91.0,
            "is_silent": True,
            "is_clipping": False,
        }
    return parse_volumedetect_output(proc.stderr)


def measure_window_max_db(video: Path, has_audio: bool, start_sec: float, dur_sec: float) -> float:
    """Measure peak dBFS inside a short head/tail window for speech-safe trimming."""
    if not has_audio or dur_sec <= 0.01:
        return -91.0
    proc = _run_ffmpeg([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
        "-ss", f"{max(0.0, start_sec):.3f}", "-t", f"{dur_sec:.3f}",
        "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-",
    ])
    if proc.returncode != 0:
        return -91.0
    return float(parse_volumedetect_output(proc.stderr)["max_db"])


def parse_signalstats_output(stderr_text: str) -> dict[str, float]:
    """Parse ffmpeg signalstats YAVG/SATAVG metadata lines from stderr."""
    text = stderr_text or ""
    ym = _YAVG_RE.findall(text)
    sm = _SATAVG_RE.findall(text)
    return {
        "yavg": round(float(ym[-1]), 2) if ym else 128.0,
        "satavg": round(float(sm[-1]), 2) if sm else 40.0,
    }


def probe_frame_color_stats(frame_path: Path) -> dict[str, float]:
    """Extract luma (YAVG) and saturation (SATAVG) from a single frame image."""
    proc = _run_ffmpeg([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
        "-i", str(frame_path),
        "-vf", "signalstats,metadata=mode=print",
        "-frames:v", "1", "-f", "null", "-",
    ])
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip()[-400:]
        raise RuntimeError(f"signalstats failed on {frame_path.name}: {tail}")
    return parse_signalstats_output(proc.stderr)


def compute_color_match_eq(
    clip_yavg: float, clip_satavg: float, target_yavg: float, target_satavg: float
) -> str:
    """Compute a gentle clamped ffmpeg eq filter string toward target luma/saturation."""
    delta_b = max(-0.08, min(0.08, ((target_yavg - clip_yavg) / 255.0) * 0.65))
    sat_ratio = max(0.88, min(1.12, target_satavg / max(8.0, clip_satavg)))
    if abs(delta_b) < 0.008 and abs(sat_ratio - 1.0) < 0.02:
        return ""
    return f"eq=brightness={delta_b:.3f}:saturation={sat_ratio:.3f}"


def fast_file_fingerprint(path: Path) -> str:
    """Compute a fast O_NOFOLLOW fingerprint from size, mtime_ns, and head/tail 64 KiB."""
    fd = os.open(str(path), os.O_RDONLY | _O_BINARY | _O_NOFOLLOW | _O_CLOEXEC)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Fingerprint target is not a regular file: {path}")
        h = hashlib.sha256()
        h.update(f"{st.st_size}:{st.st_mtime_ns}:".encode("ascii"))
        head = os.read(fd, 65536)
        h.update(head)
        if st.st_size > 65536:
            os.lseek(fd, max(0, st.st_size - 65536), os.SEEK_SET)
            h.update(os.read(fd, 65536))
        return h.hexdigest()[:24]
    finally:
        os.close(fd)


def register_shot_take(project_json_path: Path, shot_num: int, record: dict[str, Any]) -> None:
    """Persist approved shot take and bounded history (max 10) into project.json."""
    if project_json_path.is_symlink():
        raise ValueError(f"Symlink project.json rejected: {project_json_path}")
    project: dict[str, Any] = {}
    if project_json_path.is_file():
        project = json.loads(project_json_path.read_text(encoding="utf-8"))
    key = f"{shot_num:02d}"
    approved = project.setdefault("approved_shots", {})
    approved[key] = record
    hist = project.setdefault("take_history", {}).setdefault(key, [])
    hist.append(record)
    if len(hist) > 10:
        project["take_history"][key] = hist[-10:]
    vault._atomic_write_text(project_json_path, json.dumps(project, indent=2) + "\n", mode=0o660)


def resolve_registered_clips(project_json_path: Path, allow_partial: bool = False) -> list[str]:
    """Return ordered raw clip paths from project.json approved_shots."""
    if not project_json_path.is_file() or project_json_path.is_symlink():
        raise ValueError(f"project.json not found for registered clips: {project_json_path}")
    project = json.loads(project_json_path.read_text(encoding="utf-8"))
    approved = project.get("approved_shots") or {}
    if not approved:
        raise ValueError("No approved shots registered in project.json; pass --clips or run probe-and-extract first")
    nums = sorted(int(k) for k in approved.keys() if k.isdigit())
    if not nums:
        raise ValueError("approved_shots contains no valid numeric shot keys")
    if not allow_partial:
        expected = list(range(1, max(nums) + 1))
        missing = [n for n in expected if n not in nums]
        if missing:
            miss_str = ", ".join(f"S{n:02d}" for n in missing)
            raise ValueError(f"Missing registered shot(s) before assemble: {miss_str} (use --allow-partial-shots to override)")
    return [str(approved[f"{n:02d}"]["video"]) for n in nums]


def check_segment_cache(seg_path: Path, meta_path: Path, cache_key: list[Any]) -> dict[str, Any] | None:
    """Return cached segment metadata if seg_path and matching cache_key are intact."""
    if seg_path.is_symlink() or meta_path.is_symlink():
        return None
    if not seg_path.is_file() or not meta_path.is_file():
        return None
    try:
        if seg_path.stat().st_size <= 0:
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("cache_key") == cache_key and float(meta.get("duration", 0.0)) > 0.0:
            return meta
    except (OSError, ValueError, TypeError):
        return None
    return None


def write_segment_cache(meta_path: Path, payload: dict[str, Any]) -> None:
    vault._atomic_write_text(meta_path, json.dumps(payload, indent=2) + "\n", mode=0o660)


def validate_hex_color(raw: str) -> str:
    m = _HEX_COLOR_RE.fullmatch((raw or "").strip())
    if not m:
        raise ValueError(f"Invalid hex color {raw!r}; expected #RRGGBB")
    return m.group(1).upper()


def hex_to_ffmpeg_rgb(raw: str) -> str:
    return f"0x{validate_hex_color(raw)}"


def hex_to_ass_bgr(raw: str, alpha: str = "00") -> str:
    """Convert #RRGGBB to ASS &HAABBGGRR color order."""
    h = validate_hex_color(raw)
    a = alpha.upper()
    if len(a) != 2 or any(ch not in "0123456789ABCDEF" for ch in a):
        raise ValueError(f"Invalid ASS alpha {alpha!r}")
    return f"&H{a}{h[4:6]}{h[2:4]}{h[0:2]}"


def sanitize_ass_text(text: str) -> str:
    cleaned = "".join(ch for ch in (text or "") if ch == "\n" or ch == "\r" or ord(ch) >= 0x20)
    cleaned = cleaned.replace("{", "(").replace("}", ")")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    return cleaned.replace("\n", "\\N")


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000.0)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _format_ass_ts(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100.0)))
    hrs, rem = divmod(cs_total, 360_000)
    mins, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def render_end_card(
    story_dir: Path,
    aspect: str,
    *,
    headline: str,
    subheadline: str = "",
    cta: str = "",
    bg_color: str = "#0E1013",
    accent_color: str = "#C9410C",
    text_color: str = "#F9F9F8",
    out_path: Path,
) -> dict[str, Any]:
    """Render a deterministic UTF-8 brand end-card PNG with zero AI typos."""
    width, height = vault.ASPECT_DIMS[aspect]
    norm_dir = story_dir / "norm"
    vault._ensure_dir_mode(norm_dir, 0o770)

    fg_bgr = hex_to_ass_bgr(text_color)
    sub_bgr = hex_to_ass_bgr(text_color, alpha="33")
    acc_bgr = hex_to_ass_bgr(accent_color)
    bg_rgb = hex_to_ffmpeg_rgb(bg_color)
    acc_rgb = hex_to_ffmpeg_rgb(accent_color)

    if aspect == "9:16":
        hl_size, sub_size, cta_size = 64, 34, 40
        bar_w, bar_x, bar_y = 160, (width - 160) // 2, 760
        hl_margin_v, sub_margin_v, cta_margin_v = 80, -140, 280
        margin_lr = 90
    else:
        hl_size, sub_size, cta_size = 68, 34, 38
        bar_w, bar_x, bar_y = 180, (width - 180) // 2, 360
        hl_margin_v, sub_margin_v, cta_margin_v = 40, -110, 120
        margin_lr = 140

    hl_text = sanitize_ass_text(headline.strip())
    sub_text = sanitize_ass_text(subheadline.strip())
    cta_text = sanitize_ass_text(cta.strip())
    if not hl_text:
        raise ValueError("render-end-card requires a non-empty --headline")

    events = [f"Dialogue: 0,0:00:00.00,0:00:05.00,Headline,,0,0,0,,{hl_text}"]
    if sub_text:
        events.append(f"Dialogue: 0,0:00:00.00,0:00:05.00,Sub,,0,0,{max(0, sub_margin_v)},,{sub_text}")
    if cta_text:
        events.append(f"Dialogue: 0,0:00:00.00,0:00:05.00,Brand,,0,0,0,,{cta_text}")

    ass_content = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Headline,Liberation Sans,{hl_size},{fg_bgr},&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,{margin_lr},{margin_lr},{hl_margin_v},1\n"
        f"Style: Sub,Liberation Sans,{sub_size},{sub_bgr},&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,{margin_lr},{margin_lr},{hl_margin_v},1\n"
        f"Style: Brand,Liberation Sans,{cta_size},{acc_bgr},&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,0,0,2,{margin_lr},{margin_lr},{cta_margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events)
        + "\n"
    )

    ass_tmp = _next_tmp_path(norm_dir, ".ass")
    out_tmp = _next_tmp_path(out_path.parent, ".png")
    try:
        fd = os.open(str(ass_tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY | _O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(ass_content.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        vf = f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h=6:color={acc_rgb}@1:t=fill,ass=filename={ass_tmp.name}"
        proc = _run_ffmpeg(
            [
                "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", f"color=c={bg_rgb}:s={width}x{height}:d=1",
                "-vf", vf, "-frames:v", "1", str(out_tmp.resolve()),
            ],
            cwd=ass_tmp.parent,
        )
        if proc.returncode != 0:
            tail = (proc.stderr or "").strip()[-500:]
            raise RuntimeError(f"render-end-card ffmpeg failed (rc={proc.returncode}): {tail}")
        _finalize_file(out_tmp, out_path, mode=0o660)
    finally:
        if ass_tmp.exists() or ass_tmp.is_symlink():
            ass_tmp.unlink(missing_ok=True)
        if out_tmp.exists() or out_tmp.is_symlink():
            out_tmp.unlink(missing_ok=True)

    return {
        "ok": True,
        "output": str(out_path),
        "aspect": aspect,
        "width": width,
        "height": height,
        "bg_color": f"#{validate_hex_color(bg_color)}",
        "accent_color": f"#{validate_hex_color(accent_color)}",
    }


def resolve_caption_entries(
    entries: list[dict[str, Any]], timeline: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Normalize caption records to concrete start/end timestamps."""
    tl_map = {int(t["shot"]): t for t in (timeline or []) if "shot" in t}
    resolved: list[dict[str, Any]] = []
    for item in entries:
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        if "start" in item and "end" in item:
            start = max(0.0, float(item["start"]))
            end = max(start + 0.25, float(item["end"]))
        elif "shot" in item:
            s_num = int(item["shot"])
            if s_num not in tl_map:
                raise ValueError(f"Shot {s_num:02d} not present in norm/timeline.json; run assemble first")
            seg = tl_map[s_num]
            start = max(0.0, float(seg["start"]) + 0.08)
            end = max(start + 0.30, float(seg["end"]) - 0.08)
        else:
            raise ValueError(f"Caption entry must define start/end or shot: {item!r}")
        resolved.append({"start": round(start, 3), "end": round(end, 3), "text": text})
    resolved.sort(key=lambda r: r["start"])
    return resolved


def render_captions_files(
    story_dir: Path,
    aspect: str,
    entries: list[dict[str, Any]],
    timeline: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate captions.srt and social-media Safe-Zone captions.ass inside story_dir."""
    width, height = vault.ASPECT_DIMS[aspect]
    cues = resolve_caption_entries(entries, timeline=timeline)
    if not cues:
        raise ValueError("No non-empty caption cues provided")

    srt_blocks: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        srt_blocks.append(
            f"{idx}\n{_format_srt_ts(cue['start'])} --> {_format_srt_ts(cue['end'])}\n{cue['text']}\n"
        )
    srt_path = story_dir / "captions.srt"
    vault._atomic_write_text(srt_path, "\n".join(srt_blocks), mode=0o660)

    if aspect == "9:16":
        font_size, margin_l, margin_r, margin_v = 48, 84, 130, 340
    else:
        font_size, margin_l, margin_r, margin_v = 44, 120, 120, 72

    ass_events = [
        f"Dialogue: 0,{_format_ass_ts(c['start'])},{_format_ass_ts(c['end'])},Caption,,0,0,0,,{sanitize_ass_text(c['text'])}"
        for c in cues
    ]
    ass_text = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Caption,Liberation Sans,{font_size},&H00F8F9F9,&H000000FF,&H00000000,&H990E1013,-1,0,0,0,100,100,0,0,3,10,0,2,{margin_l},{margin_r},{margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(ass_events)
        + "\n"
    )
    ass_path = story_dir / "captions.ass"
    vault._atomic_write_text(ass_path, ass_text, mode=0o660)
    return {
        "ok": True,
        "cue_count": len(cues),
        "srt_path": str(srt_path),
        "ass_path": str(ass_path),
    }


def burn_in_captions(
    src_video: Path, ass_path: Path, dst_video: Path, *, max_mb: float = 58.0, duration: float = 10.0
) -> None:
    """Burn Safe-Zone ASS captions into a faststart H.264 MP4 preserving audio stream."""
    target_kbps = max(1200, min(8000, int((max_mb * 8192.0 * 0.90) / max(1.0, duration)) - 160))
    tmp_out = _next_tmp_path(dst_video.parent, ".mp4")
    try:
        proc = _run_ffmpeg(
            [
                "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src_video.resolve()),
                "-vf", f"ass=filename={ass_path.name}",
                "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-b:v", f"{target_kbps}k", "-maxrate", f"{int(target_kbps * 1.15)}k",
                "-bufsize", f"{target_kbps * 2}k",
                "-c:a", "copy", "-movflags", "+faststart", str(tmp_out.resolve()),
            ],
            cwd=ass_path.parent,
        )
        if proc.returncode != 0:
            tail = (proc.stderr or "").strip()[-500:]
            raise RuntimeError(f"burn_in_captions failed (rc={proc.returncode}): {tail}")
        _finalize_file(tmp_out, dst_video, mode=0o660)
    finally:
        if tmp_out.exists() or tmp_out.is_symlink():
            tmp_out.unlink(missing_ok=True)


def export_share_copy(
    master_mp4: Path, share_mp4: Path, *, duration: float, aspect: str, max_mb: float = 14.5
) -> dict[str, Any]:
    """Ensure a <= max_mb inline-playable share copy (fast copy or targeted transcode)."""
    cap_bytes = int(max_mb * 1024.0 * 1024.0)
    master_bytes = master_mp4.stat().st_size
    if master_bytes <= cap_bytes:
        vault._atomic_copy_file(master_mp4, share_mp4, mode=0o660)
        return {
            "path": str(share_mp4),
            "method": "copy",
            "size_mb": round(master_bytes / (1024.0 * 1024.0), 2),
        }

    dur = max(1.0, duration)
    avail_kbps = (max_mb * 8192.0 * 0.85) / dur - 128.0
    v_kbps = max(250, min(4500, int(avail_kbps)))
    tw, th = (720, 1280) if aspect == "9:16" else (1280, 720)
    vf = f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p" if v_kbps < 2000 else "format=yuv420p"

    tmp_out = _next_tmp_path(share_mp4.parent, ".mp4")
    try:
        for attempt_kbps in (v_kbps, max(200, int(v_kbps * 0.70))):
            proc = _run_ffmpeg([
                "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(master_mp4),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "medium", "-profile:v", "main", "-pix_fmt", "yuv420p",
                "-b:v", f"{attempt_kbps}k", "-maxrate", f"{attempt_kbps}k", "-bufsize", f"{attempt_kbps * 2}k",
                "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(tmp_out),
            ])
            if proc.returncode != 0:
                tail = (proc.stderr or "").strip()[-500:]
                raise RuntimeError(f"Share export failed (rc={proc.returncode}): {tail}")
            if tmp_out.stat().st_size <= cap_bytes or attempt_kbps <= 200:
                break
        final_bytes = tmp_out.stat().st_size
        _finalize_file(tmp_out, share_mp4, mode=0o660)
    finally:
        if tmp_out.exists() or tmp_out.is_symlink():
            tmp_out.unlink(missing_ok=True)

    return {
        "path": str(share_mp4),
        "method": "transcode",
        "size_mb": round(final_bytes / (1024.0 * 1024.0), 2),
        "under_cap": final_bytes <= cap_bytes,
    }

export_whatsapp_copy = export_share_copy
