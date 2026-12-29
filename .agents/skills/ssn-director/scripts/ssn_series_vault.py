#!/usr/bin/env python3
"""Delta-Motion video prompt rule compiler and persistent Series Vault for ssn-director.

Pure Python 3.12 stdlib helper imported by ssn_director_media.py.

Security invariants:
- No external process calls, no network calls, no secret access.
- Strict slug allowlist and symlink-safe realpath confinement under workspace root.
- Explicit os.chmod(tmp, 0o660) after chunked fd copy for predictable group permissions
  on Unix systems; safe O_NOFOLLOW/O_CLOEXEC/O_BINARY cross-platform fallbacks on Windows.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any, Callable

sys.dont_write_bytecode = True

_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
ASSET_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
ASPECT_DIMS: dict[str, tuple[int, int]] = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
MAX_COPY_BYTES = 268_435_456  # 256 MiB
CHUNK_BYTES = 1024 * 1024
ALLOWED_MODES = ("i2v", "t2v", "dual")
_TMP_SEQ = 0

_DIALOGUE_RE = re.compile(
    r'"([^"]*)"|\u201c([^\u201d]*)\u201d|\u201e([^\u201c\u201d]*)[\u201c\u201d]|\u00ab([^\u00bb]*)\u00bb'
)
_DEPRECATED_TAG_RE = re.compile(
    r"<\s*/?\s*(?:FIRST_FRAME|LAST_FRAME|IMAGE_REF|VIDEO_REF|STYLE_REF|REF_IMAGE)\b",
    re.IGNORECASE,
)
_IMPERATIVE_NEG_RE = re.compile(
    r"\b(?:do\s+not|don't|does\s+not|doesn't|never|avoid)\s+([a-z][a-z0-9_-]*(?:\s+[a-z][a-z0-9_-]*)?)",
    re.IGNORECASE,
)
_NO_NEG_RE = re.compile(
    r"\b(?:no|without|zero)\s+([a-z][a-z0-9_-]*(?:\s+[a-z][a-z0-9_-]*)?)",
    re.IGNORECASE,
)
_ALLOWED_IMPERATIVE_PREFIXES: tuple[str, ...] = (
    "cut",
    "cuts",
    "scene cut",
    "internal cut",
    "add music",
    "include music",
    "play music",
)
_ALLOWED_NO_PREFIXES: tuple[str, ...] = (
    "scene cut",
    "internal cut",
    "jump cut",
    "camera cut",
    "cut",
    "music",
    "background music",
    "musical",
    "score",
    "soundtrack",
    "dialogue",
    "speech",
    "voice",
    "vocal",
    "narration",
    "subtitle",
    "caption",
)
_BUZZWORD_RE = re.compile(
    r"\b(?:4k|8k|uhd|hyperrealistic|hyper-realistic|ultra-realistic|ultrarealistic|"
    r"masterpiece|best\s+quality|award-winning|photorealistic|"
    r"trending\s+on\s+artstation|unreal\s+engine)\b",
    re.IGNORECASE,
)
_OPTICAL_TERMS_RE = re.compile(
    r"\b(?:mm|lens|anamorphic|shallow|tungsten|daylight|backlight|"
    r"chiaroscuro|dolly|tripod|handheld)\b",
    re.IGNORECASE,
)
_STATIC_CAM_RE = re.compile(r"\b(?:static|locked-off)\b", re.IGNORECASE)
_MOVING_CAM_RE = re.compile(
    r"\b(?:dolly|push-in|pull-back|pan|pans|panning|tracking|orbit|crane|whip)\b",
    re.IGNORECASE,
)
_CAM_FAMILIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dolly", re.compile(r"\b(?:dolly|push-in|pull-back)\b", re.IGNORECASE)),
    ("pan", re.compile(r"\b(?:pan|pans|panning)\b", re.IGNORECASE)),
    ("tilt", re.compile(r"\b(?:tilt|tilts|tilting)\b", re.IGNORECASE)),
    ("orbit", re.compile(r"\b(?:orbit|orbits|arc|arcing)\b", re.IGNORECASE)),
    ("crane", re.compile(r"\b(?:crane|jib)\b", re.IGNORECASE)),
    ("handheld", re.compile(r"\bhandheld\b", re.IGNORECASE)),
)
_SHOT_INDEX_RE = re.compile(r"^shot(\d{2})_last_frame\.png$")
_ASSET_EXT_ALLOWLIST = {".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def _validate_slug(slug: str) -> str:
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(f"Invalid slug {slug!r}; must match {SLUG_RE.pattern}")
    return slug


def _sanitize_asset_key(raw_key: str) -> str:
    key = re.sub(r"[^a-z0-9_-]+", "-", raw_key.strip().lower()).strip("-_")
    key = key[:48].rstrip("-_")
    if not key or not ASSET_NAME_RE.fullmatch(key):
        raise ValueError(f"Invalid asset name {raw_key!r}")
    return key


def _next_tmp_path(parent: Path, suffix: str) -> Path:
    global _TMP_SEQ
    _TMP_SEQ += 1
    return parent / f".tmp-{os.getpid()}-{_TMP_SEQ}{suffix}"


def _ensure_dir_mode(path: Path, mode: int = 0o770) -> None:
    if path.is_symlink():
        raise ValueError(f"Symlink directory rejected: {path}")
    path.mkdir(exist_ok=True)
    if not path.is_dir() or path.is_symlink():
        raise ValueError(f"Path is not a real directory: {path}")
    try:
        os.chmod(path, mode)
    except PermissionError:
        pass


def _check_no_symlink_components(base: Path, candidate: Path) -> None:
    rel = candidate.relative_to(base)
    cur = base
    for part in rel.parts:
        cur = cur / part
        st = os.lstat(str(cur))
        if stat.S_ISLNK(st.st_mode):
            raise ValueError(f"Symlink path component rejected: {cur}")


def _atomic_write_text(target: Path, content: str, mode: int = 0o660) -> None:
    tmp = _next_tmp_path(target.parent, ".txt")
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY | _O_NOFOLLOW, 0o600)
        try:
            data = content.replace("\r\n", "\n").encode("utf-8")
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        os.chmod(str(tmp), mode)
        os.replace(str(tmp), str(target))
    finally:
        if tmp.exists() or tmp.is_symlink():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_copy_file(
    src: Path,
    dst: Path,
    mode: int = 0o660,
    max_bytes: int = MAX_COPY_BYTES,
) -> int:
    """Copy src to dst atomically using safe binary fds and explicit chmod 0o660."""
    if dst.is_symlink():
        raise ValueError(f"Symlink destination rejected: {dst}")
    src_fd = os.open(str(src), os.O_RDONLY | _O_BINARY | _O_NOFOLLOW | _O_CLOEXEC)
    tmp = _next_tmp_path(dst.parent, ".bin")
    copied = 0
    try:
        st = os.fstat(src_fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Source is not a regular file: {src}")
        if st.st_size <= 0 or st.st_size > max_bytes:
            raise ValueError(f"Source file size out of bounds (1..{max_bytes}): {src}")

        dst_fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY | _O_NOFOLLOW, 0o600)
        try:
            while True:
                chunk = os.read(src_fd, CHUNK_BYTES)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > max_bytes:
                    raise ValueError(f"Source exceeded max copy cap ({max_bytes} bytes): {src}")
                view = memoryview(chunk)
                written = 0
                while written < len(chunk):
                    written += os.write(dst_fd, view[written:])
            os.fsync(dst_fd)
        finally:
            os.close(dst_fd)

        os.chmod(str(tmp), mode)
        os.replace(str(tmp), str(dst))
    finally:
        os.close(src_fd)
        if tmp.exists() or tmp.is_symlink():
            try:
                tmp.unlink()
            except OSError:
                pass
    return copied


def _strip_quoted_dialogue(text: str) -> tuple[str, int]:
    """Replace quoted spoken dialogue with DIALOGUE placeholder tokens."""
    dialogue_words = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal dialogue_words
        spoken = next((g for g in match.groups() if g is not None), "")
        dialogue_words += len(spoken.split())
        return " DIALOGUE "

    stripped = _DIALOGUE_RE.sub(_repl, text)
    return stripped, dialogue_words


def validate_video_prompt(prompt: str, mode: str = "i2v") -> dict[str, Any]:
    """Compile and validate an AI video generation prompt against 7 continuity rules."""
    if mode not in ALLOWED_MODES:
        raise ValueError(f"Invalid prompt mode {mode!r}; expected one of {ALLOWED_MODES}")

    clean_prompt = (prompt or "").strip()
    non_dialogue, dialogue_words = _strip_quoted_dialogue(clean_prompt)
    lower_full = clean_prompt.lower()
    lower_prose = non_dialogue.lower()
    word_count = len(clean_prompt.split())
    non_dialogue_words = len(non_dialogue.split())

    errors: list[str] = []
    warnings: list[str] = []
    hints: list[str] = []

    if word_count < 10:
        errors.append("Prompt is too short (< 10 words); provide the 6-line Delta-Motion shot brief.")

    # Rule 1: Mandatory single-shot continuity lock against auto-montage cuts.
    has_single = any(
        tok in lower_full for tok in ("single continuous", "unbroken shot", "one continuous shot")
    )
    has_no_cuts = any(
        tok in lower_full for tok in ("no scene cuts", "no internal cuts", "zero cuts")
    )
    if not (has_single and has_no_cuts):
        errors.append(
            "Rule 1: Missing continuity lock ('Single continuous unbroken shot, no scene cuts.')."
        )
        hints.append("Start line 1 with: Single continuous unbroken shot, no scene cuts.")

    # Rule 2: Reject deprecated angle-bracket reference tags.
    dep_tags = _DEPRECATED_TAG_RE.findall(clean_prompt)
    if dep_tags:
        errors.append(f"Rule 2: Deprecated reference tag(s) rejected: {', '.join(sorted(set(dep_tags)))}.")
        hints.append("Use plain English instead: Use the attached image as the exact opening frame.")

    # Rule 3: I2V plain-English anchor and token-dilution ceiling.
    if mode == "i2v":
        has_anchor = any(
            tok in lower_full
            for tok in ("opening frame", "starting frame", "first frame", "attached image", "attached frame")
        )
        if not has_anchor:
            errors.append(
                "Rule 3: Missing plain-English I2V frame anchor ('Use the attached image as the exact opening frame.')."
            )
        if non_dialogue_words > 120 or word_count > 160:
            errors.append(
                f"Rule 3: I2V prompt exceeds compact budget ({non_dialogue_words}/120 non-dialogue words, "
                f"{word_count}/160 total words). Do not paste STYLE_LOCK/CHARACTER_LOCK/LOCATION_LOCK over first_frame."
            )
            hints.append("Trim static visual description and keep only camera, delta motion, anchor line, and sound design.")
        if not any(tok in lower_prose for tok in ("remain", "unchanged", "still", "locked-off", "consistent")):
            warnings.append(
                "Rule 3: Consider adding 'Background, lighting, and wardrobe remain completely still and unchanged.'"
            )
    elif mode == "dual":
        if non_dialogue_words > 130 or word_count > 170:
            errors.append(
                f"Rule 3: Dual-frame prompt exceeds compact budget ({non_dialogue_words}/130 non-dialogue words, "
                f"{word_count}/170 total words)."
            )

    # Rule 4: Visual negation backfire trap on non-dialogue prose.
    flagged_negations: list[str] = []
    for m in _IMPERATIVE_NEG_RE.finditer(non_dialogue):
        phrase = " ".join(m.group(1).lower().split())
        if not any(phrase.startswith(pfx) for pfx in _ALLOWED_IMPERATIVE_PREFIXES):
            flagged_negations.append(m.group(0).strip())
    for m in _NO_NEG_RE.finditer(non_dialogue):
        phrase = " ".join(m.group(1).lower().split())
        if not any(phrase.startswith(pfx) for pfx in _ALLOWED_NO_PREFIXES):
            flagged_negations.append(m.group(0).strip())
    if flagged_negations:
        uniq = sorted(set(flagged_negations))
        errors.append(f"Rule 4: Visual negation backfire detected: {', '.join(uniq)}.")
        hints.append(
            "Rewrite visual exclusions as positive visible states (for example 'stays latched shut', "
            "'empty room', or 'locked-off static tripod camera')."
        )

    # Rule 5: Vague AI buzzwords.
    buzz = sorted({m.group(0).lower() for m in _BUZZWORD_RE.finditer(non_dialogue)})
    if buzz:
        errors.append(f"Rule 5: Inert AI buzzword(s) rejected: {', '.join(buzz)}.")
        hints.append("Replace buzzwords with concrete focal length, light source direction, and surface texture.")
    if "cinematic" in lower_prose and not _OPTICAL_TERMS_RE.search(non_dialogue):
        warnings.append(
            "Rule 5: 'cinematic' appears without concrete lens or lighting terms (e.g. '35mm lens', 'tungsten backlight')."
        )

    # Rule 6: Conflicting or overloaded camera directives.
    if _STATIC_CAM_RE.search(non_dialogue) and _MOVING_CAM_RE.search(non_dialogue):
        errors.append("Rule 6: Conflicting camera directives (static/locked-off combined with moving camera verb).")
        hints.append("Pick either a locked-off tripod shot or ONE smooth camera move.")
    active_families = [name for name, rx in _CAM_FAMILIES if rx.search(non_dialogue)]
    if len(active_families) >= 3:
        warnings.append(
            f"Rule 6: {len(active_families)} camera-motion families combined ({', '.join(active_families)}); aim for max 1."
        )

    # Rule 7: Mandatory diegetic audio directive and music suppression.
    has_audio_label = ("sound design:" in lower_full) or ("audio:" in lower_full)
    has_music_stop = any(
        tok in lower_full for tok in ("no music", "no background music", "no musical score")
    )
    if not (has_audio_label and has_music_stop):
        errors.append("Rule 7: Missing 'Sound design: ...' directive and explicit 'No background music.' clause.")
        hints.append("End with: Sound design: <room tone, physical foley, dialogue or No dialogue>. No background music.")

    return {
        "ok": len(errors) == 0,
        "mode": mode,
        "word_count": word_count,
        "non_dialogue_word_count": non_dialogue_words,
        "dialogue_word_count": dialogue_words,
        "errors": errors,
        "warnings": warnings,
        "rewrite_hints": hints,
    }


def _ensure_series_dirs(ws_root: Path, series_slug: str) -> dict[str, Path]:
    _validate_slug(series_slug)
    out_dir = ws_root / "out"
    _ensure_dir_mode(out_dir, 0o770)
    series_root = out_dir / "series"
    _ensure_dir_mode(series_root, 0o770)
    s_dir = series_root / series_slug
    _ensure_dir_mode(s_dir, 0o770)
    if not s_dir.resolve(strict=True).is_relative_to(ws_root):
        raise ValueError(f"Series directory escapes workspace root: {s_dir}")
    assets_dir = s_dir / "assets"
    chars_dir = assets_dir / "characters"
    locs_dir = assets_dir / "locations"
    props_dir = assets_dir / "props"
    audio_dir = assets_dir / "audio"
    episodes_dir = s_dir / "episodes"
    for d in (assets_dir, chars_dir, locs_dir, props_dir, audio_dir, episodes_dir):
        _ensure_dir_mode(d, 0o770)
    return {
        "series_root": series_root,
        "series": s_dir,
        "assets": assets_dir,
        "characters": chars_dir,
        "locations": locs_dir,
        "props": props_dir,
        "audio": audio_dir,
        "episodes": episodes_dir,
    }


def harvest_story_md(story_md_path: Path, ws_root: Path | None = None) -> dict[str, Any]:
    """Extract lock blocks and master asset paths from STORY.md."""
    result: dict[str, Any] = {
        "style_lock": "",
        "character_locks": {},
        "location_locks": {},
        "characters": {},
        "locations": {},
        "props": {},
    }
    if not story_md_path.is_file() or story_md_path.is_symlink():
        return result



    section = ""
    style_lines: list[str] = []
    for raw_line in story_md_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            hdr = line[3:].lower()
            if "style_lock" in hdr:
                section = "style"
            elif "character_lock" in hdr or "location_lock" in hdr:
                section = "locks"
            elif "master reference" in hdr or "master asset" in hdr:
                section = "assets"
            else:
                section = ""
            continue
        if not line or line == "---":
            continue

        if section == "style" and not line.startswith("<"):
            if "<fill" not in line.lower():
                style_lines.append(line.lstrip("- ").strip())
        elif section == "locks" and line.startswith("-"):
            m = re.match(r"^-\s*\*{0,2}`?([A-Za-z0-9_ -]+?)`?\*{0,2}:\s*(.+)$", line)
            if not m:
                continue
            label = m.group(1).strip()
            val = m.group(2).strip().strip("`")
            if "<" in val and ">" in val:
                continue
            key = _sanitize_asset_key(label)
            if label.upper().startswith("LOC_") or "location" in label.lower():
                result["location_locks"][key] = val
            else:
                result["character_locks"][key] = val
        elif section == "assets" and line.startswith("-"):
            if "<" in line and ">" in line:
                continue
            if ":" not in line:
                continue
            lhs, rhs = line.split(":", 1)
            rhs = rhs.strip()
            bt = re.search(r"`([^`]+)`", rhs)
            token = (bt.group(1) if bt else (rhs.split()[0] if rhs else "")).strip().strip("\"'")
            token = token.rstrip(".,)")
            if not token or token.endswith("/"):
                continue
            if Path(token).suffix.lower() not in _ASSET_EXT_ALLOWLIST:
                continue
            if ws_root is not None:
                p_tok = Path(token)
                if p_tok.is_absolute():
                    cand = p_tok
                elif token.startswith(f"{ws_root.name}/"):
                    cand = ws_root.parent / token
                else:
                    cand = ws_root / token
                try:
                    resolved = cand.resolve(strict=False)
                    if not resolved.is_relative_to(ws_root.resolve()):
                        continue
                    asset_path = str(cand)
                except (OSError, ValueError):
                    continue
            else:
                asset_path = token
            lm = re.match(r"^-\s*\*{0,2}`?([A-Za-z0-9_ -]+?)`?\*{0,2}$", lhs.strip())
            raw_label = lm.group(1).strip() if lm else Path(asset_path).stem
            key = _sanitize_asset_key(raw_label)
            up = raw_label.upper()
            if up.startswith("LOC_") or "location" in raw_label.lower() or "plate" in raw_label.lower():
                result["locations"][key] = asset_path
            elif up.startswith("PROP_") or "prop" in raw_label.lower():
                result["props"][key] = asset_path
            else:
                result["characters"][key] = asset_path

    if style_lines:
        result["style_lock"] = " ".join(style_lines)
    return result


def _parse_kv_items(items: list[str] | None) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw in items or []:
        if "=" not in raw:
            raise ValueError(f"Expected NAME=PATH pair, got {raw!r}")
        name, path_val = raw.split("=", 1)
        key = _sanitize_asset_key(name)
        if not path_val.strip():
            raise ValueError(f"Empty path for asset {name!r}")
        parsed[key] = path_val.strip()
    return parsed


def _find_latest_last_frame(story_dir: Path) -> Path | None:
    frames_dir = story_dir / "frames"
    if not frames_dir.is_dir() or frames_dir.is_symlink():
        return None
    best: tuple[int, Path] | None = None
    for entry in frames_dir.iterdir():
        if entry.is_symlink() or not entry.is_file():
            continue
        m = _SHOT_INDEX_RE.fullmatch(entry.name)
        if m:
            idx = int(m.group(1))
            if best is None or idx > best[0]:
                best = (idx, entry)
    return best[1] if best else None


def _render_series_bible(series: dict[str, Any]) -> str:
    lines = [
        f"# SERIES BIBLE: {series['series_slug']}",
        "",
        f"- **Aspect Ratio (Locked):** `{series['aspect']}` (`{series['width']}x{series['height']}`)",
        f"- **Frame Rate (Locked):** `{series['fps']} fps`",
        f"- **Archived Episodes:** `{len(series['episodes'])}`",
        f"- **Latest Cliffhanger:** {series.get('latest_cliffhanger') or 'none recorded'}",
        f"- **Latest Last Frame:** `{series.get('latest_last_frame') or 'none'}`",
        "",
        "## STYLE_LOCK (Stage 2/3 still reference images only)",
        series.get("style_lock") or "- <not yet recorded>",
        "",
        "## Frozen Master Assets (Permanent Series Vault)",
    ]
    for category in ("characters", "locations", "props"):
        assets = series["assets"].get(category, {})
        if assets:
            lines.append(f"### {category.capitalize()}")
            for name, path_val in sorted(assets.items()):
                lines.append(f"- `{name}`: `{path_val}`")
    if series["assets"].get("music_theme"):
        lines.append("### Audio")
        lines.append(f"- `music_theme`: `{series['assets']['music_theme']}`")
    lines.extend(["", "## Episode Chronicle", "| Ep | Slug | Title | Summary | Cliffhanger |", "| :---: | :--- | :--- | :--- | :--- |"])
    for ep in series["episodes"]:
        lines.append(
            f"| {ep['episode']:02d} | `{ep['story_slug']}` | {ep.get('title') or ep['story_slug']} | "
            f"{ep.get('summary') or '-'} | {ep.get('cliffhanger') or '-'} |"
        )
    return "\n".join(lines) + "\n"


def _rebuild_series_index(series_root: Path) -> Path:
    rows: list[str] = []
    if series_root.is_dir() and not series_root.is_symlink():
        for entry in sorted(series_root.iterdir()):
            if entry.is_symlink() or not entry.is_dir():
                continue
            meta_file = entry / "series.json"
            if meta_file.is_symlink() or not meta_file.is_file():
                continue
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            ep_count = len(data.get("episodes", []))
            chars = len(data.get("assets", {}).get("characters", {}))
            locs = len(data.get("assets", {}).get("locations", {}))
            cliff = (data.get("latest_cliffhanger") or "-").replace("|", "/")
            rows.append(
                f"| `{data['series_slug']}` | `{data['aspect']}` | {ep_count} | {chars} | {locs} | {cliff} |"
            )
    lines = [
        "# SERIES VAULT INDEX",
        "",
        "Persistent archive of multi-episode stories, frozen master reference sheets, and episode cliffhangers.",
        "",
        "| Series Slug | Aspect | Episodes | Characters | Locations | Latest Cliffhanger |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    lines.extend(rows or ["| *(empty)* | - | 0 | 0 | 0 | - |"])
    idx_path = series_root / "INDEX.md"
    _atomic_write_text(idx_path, "\n".join(lines) + "\n", mode=0o660)
    return idx_path


def list_series(ws_root: Path) -> dict[str, Any]:
    """Return structured summary list of all archived series."""
    series_root = ws_root / "out" / "series"
    if not series_root.exists():
        return {"ok": True, "series_root": str(series_root), "count": 0, "series": []}
    if series_root.is_symlink() or not series_root.is_dir():
        raise ValueError(f"Series root is not a real directory: {series_root}")
    _check_no_symlink_components(ws_root, series_root.resolve(strict=True))
    items: list[dict[str, Any]] = []
    for entry in sorted(series_root.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        meta_file = entry / "series.json"
        if meta_file.is_symlink() or not meta_file.is_file():
            continue
        data = json.loads(meta_file.read_text(encoding="utf-8"))
        items.append({
            "series_slug": data["series_slug"],
            "aspect": data["aspect"],
            "fps": data["fps"],
            "episode_count": len(data.get("episodes", [])),
            "latest_episode": data.get("latest_episode", 0),
            "characters": sorted(data.get("assets", {}).get("characters", {}).keys()),
            "locations": sorted(data.get("assets", {}).get("locations", {}).keys()),
            "props": sorted(data.get("assets", {}).get("props", {}).keys()),
            "latest_cliffhanger": data.get("latest_cliffhanger", ""),
            "latest_last_frame": data.get("latest_last_frame", ""),
        })
    return {"ok": True, "series_root": str(series_root), "count": len(items), "series": items}


def show_series(ws_root: Path, series_slug: str) -> dict[str, Any]:
    """Return full archived series metadata and vault paths."""
    _validate_slug(series_slug)
    s_dir = ws_root / "out" / "series" / series_slug
    if not s_dir.exists():
        raise ValueError(f"Archived series not found: {series_slug}")
    if s_dir.is_symlink() or not s_dir.is_dir():
        raise ValueError(f"Series path is not a real directory: {s_dir}")
    resolved = s_dir.resolve(strict=True)
    if not resolved.is_relative_to(ws_root):
        raise ValueError(f"Series path escapes workspace root: {series_slug}")
    _check_no_symlink_components(ws_root, resolved)
    meta_file = resolved / "series.json"
    if meta_file.is_symlink() or not meta_file.is_file():
        raise ValueError(f"Series metadata missing: {meta_file}")
    data = json.loads(meta_file.read_text(encoding="utf-8"))
    return {
        "ok": True,
        "series_dir": str(resolved),
        "series_bible_md": str(resolved / "SERIES_BIBLE.md"),
        "series": data,
    }


def archive_episode(
    ws_root: Path,
    resolve_fn: Callable[[str, Path], Path],
    *,
    series_slug: str,
    story_slug: str,
    title: str = "",
    episode: int | None = None,
    summary: str = "",
    cliffhanger: str = "",
    characters: list[str] | None = None,
    locations: list[str] | None = None,
    props: list[str] | None = None,
    music_theme: str = "",
    last_frame: str = "",
    include_final_video: bool = False,
) -> dict[str, Any]:
    """Freeze master assets and episode snapshot into the persistent Series Vault."""
    _validate_slug(series_slug)
    _validate_slug(story_slug)

    story_dir = ws_root / "out" / "stories" / story_slug
    if not story_dir.is_dir() or story_dir.is_symlink():
        raise ValueError(f"Story directory not found: {story_dir}")
    story_resolved = story_dir.resolve(strict=True)
    if not story_resolved.is_relative_to(ws_root):
        raise ValueError(f"Story directory escapes workspace root: {story_slug}")
    _check_no_symlink_components(ws_root, story_resolved)

    proj_file = story_resolved / "project.json"
    if not proj_file.is_file() or proj_file.is_symlink():
        raise ValueError(f"project.json missing for story {story_slug!r}")
    project = json.loads(proj_file.read_text(encoding="utf-8"))
    aspect = project.get("aspect", "")
    if aspect not in ASPECT_DIMS:
        raise ValueError(f"Unsupported story aspect {aspect!r}")
    width, height = ASPECT_DIMS[aspect]
    fps = int(project.get("fps", 30))

    dirs = _ensure_series_dirs(ws_root, series_slug)
    series_json_path = dirs["series"] / "series.json"
    if series_json_path.is_file() and not series_json_path.is_symlink():
        series = json.loads(series_json_path.read_text(encoding="utf-8"))
        if series.get("aspect") != aspect:
            raise ValueError(
                f"Aspect mismatch: series {series_slug!r} is locked to {series.get('aspect')}, story is {aspect}"
            )
    else:
        series = {
            "series_slug": series_slug,
            "aspect": aspect,
            "width": width,
            "height": height,
            "fps": fps,
            "style_lock": "",
            "character_locks": {},
            "location_locks": {},
            "assets": {"characters": {}, "locations": {}, "props": {}, "music_theme": ""},
            "episodes": [],
            "latest_episode": 0,
            "latest_cliffhanger": "",
            "latest_last_frame": "",
        }

    story_md_path = story_resolved / "STORY.md"
    harvested = harvest_story_md(story_md_path, ws_root=ws_root)
    if harvested["style_lock"] and not series["style_lock"]:
        series["style_lock"] = harvested["style_lock"]
    for k, v in harvested["character_locks"].items():
        series["character_locks"].setdefault(k, v)
    for k, v in harvested["location_locks"].items():
        series["location_locks"].setdefault(k, v)

    warnings: list[str] = []
    explicit_map = {
        "characters": _parse_kv_items(characters),
        "locations": _parse_kv_items(locations),
        "props": _parse_kv_items(props),
    }

    for category in ("characters", "locations", "props"):
        # Harvested entries warn on pruned/missing files, but still fail closed on security violations.
        for key, raw_path in harvested[category].items():
            if key in explicit_map[category]:
                continue
            try:
                src = resolve_fn(raw_path, ws_root)
            except ValueError as exc:
                msg = str(exc)
                if "not found" in msg.lower():
                    warnings.append(f"harvested {category}/{key} skipped ({msg})")
                    continue
                raise
            ext = src.suffix.lower() if src.suffix.lower() in _ASSET_EXT_ALLOWLIST else ".png"
            dst = dirs[category] / f"{key}{ext}"
            _atomic_copy_file(src, dst, mode=0o660)
            series["assets"][category][key] = str(dst)

        # Explicit CLI entries always fail closed.
        for key, raw_path in explicit_map[category].items():
            src = resolve_fn(raw_path, ws_root)
            ext = src.suffix.lower() if src.suffix.lower() in _ASSET_EXT_ALLOWLIST else ".png"
            dst = dirs[category] / f"{key}{ext}"
            _atomic_copy_file(src, dst, mode=0o660)
            series["assets"][category][key] = str(dst)

    if music_theme:
        src_music = resolve_fn(music_theme, ws_root)
        ext = src_music.suffix.lower() if src_music.suffix.lower() in _ASSET_EXT_ALLOWLIST else ".mp3"
        dst_music = dirs["audio"] / f"theme{ext}"
        _atomic_copy_file(src_music, dst_music, mode=0o660)
        series["assets"]["music_theme"] = str(dst_music)

    existing_ep = next((e for e in series["episodes"] if e["story_slug"] == story_slug), None)
    if episode is not None:
        if episode < 1 or episode > 999:
            raise ValueError("--episode must be between 1 and 999")
        ep_num = episode
    elif existing_ep is not None:
        ep_num = int(existing_ep["episode"])
    else:
        ep_num = int(series.get("latest_episode", 0)) + 1

    ep_dir = dirs["episodes"] / f"ep{ep_num:02d}_{story_slug}"
    _ensure_dir_mode(ep_dir, 0o770)
    _atomic_copy_file(proj_file, ep_dir / "project.json", mode=0o660)
    if story_md_path.is_file() and not story_md_path.is_symlink():
        _atomic_copy_file(story_md_path, ep_dir / "STORY.md", mode=0o660)
    sb_src = story_resolved / "storyboard_sheet.jpg"
    if sb_src.is_file() and not sb_src.is_symlink():
        _atomic_copy_file(sb_src, ep_dir / "storyboard_sheet.jpg", mode=0o660)

    cliff_src: Path | None = None
    if last_frame:
        cliff_src = resolve_fn(last_frame, ws_root)
    else:
        cliff_src = _find_latest_last_frame(story_resolved)
    cliff_dst_str = ""
    if cliff_src is not None:
        cliff_dst = ep_dir / "cliffhanger_last_frame.png"
        latest_dst = dirs["series"] / "latest_last_frame.png"
        _atomic_copy_file(cliff_src, cliff_dst, mode=0o660)
        _atomic_copy_file(cliff_src, latest_dst, mode=0o660)
        cliff_dst_str = str(cliff_dst)
        series["latest_last_frame"] = str(latest_dst)

    final_archived = False
    final_src = story_resolved / "final_story.mp4"
    if include_final_video and final_src.is_file() and not final_src.is_symlink():
        _atomic_copy_file(final_src, ep_dir / "final_story.mp4", mode=0o660)
        final_archived = True

    ep_entry = {
        "episode": ep_num,
        "story_slug": story_slug,
        "title": title or story_slug,
        "summary": summary.replace("|", "/").strip(),
        "cliffhanger": cliffhanger.replace("|", "/").strip(),
        "episode_dir": str(ep_dir),
        "cliffhanger_last_frame": cliff_dst_str,
        "final_video_archived": final_archived,
    }
    series["episodes"] = [e for e in series["episodes"] if e["story_slug"] != story_slug]
    series["episodes"].append(ep_entry)
    series["episodes"].sort(key=lambda e: int(e["episode"]))
    series["latest_episode"] = max(int(e["episode"]) for e in series["episodes"])
    if cliffhanger:
        series["latest_cliffhanger"] = cliffhanger.strip()

    _atomic_write_text(series_json_path, json.dumps(series, indent=2) + "\n", mode=0o660)
    bible_path = dirs["series"] / "SERIES_BIBLE.md"
    _atomic_write_text(bible_path, _render_series_bible(series), mode=0o660)
    index_path = _rebuild_series_index(dirs["series_root"])

    return {
        "ok": True,
        "series_slug": series_slug,
        "episode": ep_num,
        "story_slug": story_slug,
        "series_dir": str(dirs["series"]),
        "episode_dir": str(ep_dir),
        "series_json": str(series_json_path),
        "series_bible_md": str(bible_path),
        "index_md": str(index_path),
        "latest_last_frame": series.get("latest_last_frame", ""),
        "frozen_characters": len(series["assets"]["characters"]),
        "frozen_locations": len(series["assets"]["locations"]),
        "frozen_props": len(series["assets"]["props"]),
        "final_video_archived": final_archived,
        "warnings": warnings,
    }


def build_sequel_story_template(slug: str, series_data: dict[str, Any], shots: int) -> str:
    """Build Episode N+1 STORY.md pre-filled with frozen Series Vault references."""
    aspect = series_data["aspect"]
    w, h = ASPECT_DIMS[aspect]
    next_ep = int(series_data.get("latest_episode", 0)) + 1
    prev_summary = ""
    if series_data.get("episodes"):
        prev_summary = series_data["episodes"][-1].get("summary") or ""
    lines = [
        f"# STORY BIBLE: {slug} (Series `{series_data['series_slug']}` - Episode {next_ep:02d})",
        "",
        f"- **Series Slug:** `{series_data['series_slug']}` (Episode `{next_ep:02d}`)",
        f"- **Aspect Ratio (Locked from Series):** `{aspect}` (`{w}x{h}`)",
        f"- **Frame Rate (Locked from Series):** `{series_data['fps']} fps`",
        f"- **Planned Shots:** `{shots}` (aim for 5-8s each; single micro-action per shot)",
        f"- **Previous Episode Recap:** {prev_summary or '<summarize prior episode>'}",
        f"- **Open Cliffhanger:** {series_data.get('latest_cliffhanger') or '<none recorded>'}",
        f"- **Match-Cut Opening Frame:** `{series_data.get('latest_last_frame') or '<none>'}`",
        "- **Audio Rule:** Native dialogue/SFX only inside generated video clips (`Sound design: ... No background music.`); single instrumental underscore ducked in Stage 6.",
        "",
        "## STYLE_LOCK (Stage 2 & 3 still reference images ONLY; use 6-line Delta-Motion brief in Stage 4)",
        series_data.get("style_lock") or "- <fill before Stage 2>",
        "",
        "## CHARACTER_LOCK & LOCATION_LOCK (Stage 2 & 3 still reference images ONLY)",
    ]
    for k, v in sorted(series_data.get("character_locks", {}).items()):
        lines.append(f"- `{k}`: {v}")
    for k, v in sorted(series_data.get("location_locks", {}).items()):
        lines.append(f"- `{k}`: {v}")
    lines.extend(["", "## Master Reference Paths (Frozen Series Vault)"])
    for category in ("characters", "locations", "props"):
        for k, v in sorted(series_data.get("assets", {}).get(category, {}).items()):
            lines.append(f"- `{k}`: `{v}`")
    if series_data.get("assets", {}).get("music_theme"):
        lines.append(f"- `music_theme`: `{series_data['assets']['music_theme']}`")
    lines.extend([
        "",
        "## Causal Shot Manifest (Therefore / But)",
        "| Shot | Dur (s) | Connector | Micro-Action & Beat | Camera / 180 Axis | Anchor Mode | Visual Bridge |",
        "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |",
    ])
    for i in range(1, shots + 1):
        conn = "CALLBACK" if i == 1 else "THEREFORE/BUT"
        mode = "Mode B: match_cut (from latest_last_frame.png)" if i == 1 and series_data.get("latest_last_frame") else "Mode A|B"
        lines.append(f"| S{i:02d} | 6 | {conn} | <one action> | <framing + eyeline> | {mode} | <bridge> |")
    return "\n".join(lines) + "\n"
