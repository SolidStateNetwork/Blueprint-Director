---
name: python
description: "SolidStateNetwork Python 3.11+ rules for strict typing, immutable data contracts, safe subprocesses, and pytest/unittest."
paths:
  - "**/*.py"
  - "**/*.pyi"
  - "**/pyproject.toml"
---

# Python 3.11+ Stack Rules

## Toolchain & Module Discipline

- Target **Python 3.11+** with complete type annotations on all public functions, methods, and return signatures.
- Use ** one** consistent formatter/linter pipeline per repository (`ruff check` + `ruff format` + `mypy`/`pyright` as configured in `pyproject.toml` and `AGENTS.md`); do not layer conflicting formatters.
- Keep modules focused (`<= 300` lines recommended), prefer standard library modules (`pathlib`, `dataclasses`, `sqlite3`, `urllib`, `unittest`, `typing`) before proposing any external package.

## Data Modeling & Boundary Validation

- Model value objects with `@dataclass(frozen=True, slots=True)` or `NamedTuple` so cross-module payloads remain immutable and hashable.
- Validate untrusted dicts, CLI arguments, environment variables, and JSON payloads fail-closed at entry boundaries; reject unexpected keys and out-of-range values explicitly.
- Use `pathlib.Path` with `.resolve()` containment checks and `is_symlink()` guards whenever handling user-supplied paths across Windows and Linux.

```python
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True, slots=True)
class SafeTarget:
    root: Path
    path: Path

def resolve_contained(root: Path, rel: str) -> SafeTarget:
    base = root.resolve()
    candidate = (base / rel).resolve()
    if not candidate.is_relative_to(base) or (base / rel).is_symlink():
        raise ValueError(f"Path escapes workspace root: {rel}")
    return SafeTarget(root=base, path=candidate)
```

## Error Handling, Subprocesses & Database Safety

- Raise specific domain exceptions (`ValueError`, custom `AppError`) with `raise ... from err` to preserve tracebacks; never write bare `except:` or silent `except Exception: pass`.
- Always pass explicit `encoding="utf-8"` on `Path.read_text` / `write_text` / `open` so Windows `cp1252` defaults never corrupt UTF-8 files.
- Execute external commands with `subprocess.run([...], check=True, shell=False, timeout=...)` using list arguments; never interpolate untrusted strings into `shell=True`.
- Use parameterized SQL placeholders (`?` or `%s` driver parameters) exclusively and manage connections/files via `with` context managers.

## Testing Discipline

- Follow `Red -> Green -> Refactor` using `pytest` or `python3 -m unittest`, isolating filesystem state in `tmp_path` / `TemporaryDirectory` fixtures and asserting exact failure exceptions (`pytest.raises` / `assertRaises`).
