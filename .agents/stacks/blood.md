---
description: Native Blood v0.0.26 language, capability-isolation, ownership, lint, and testing conventions for Blueprint-Director.
paths:
  - "**/*.blood"
  - "**/package.blood"
  - "**/workspace.blood"
  - "**/blood-lint.json"
---

# Blood Stack Contract (`v0.0.26`)

## 1. Pure Blood Mandate
- Target Blood `0.0.26` pinned in `.blood-version` with 4 platform SHA-256 checksums.
- Zero Python (`.py`), Rust (`.rs`), Node.js (`.mjs`/`.js`/`.ts`), `Cargo.toml`, `pyproject.toml`, or `package.json` files are allowed in the repository.
- Keep every `.blood` source file `<= 300` lines with `LF` line endings and `//` or `///` comments only (never `/* */`).

## 2. Capability Isolation & Supply Chain
- Declare explicit least-privilege `caps` in every `packages/*/package.blood`.
- `ssn_common` must never declare `.Process` or `.Net`.
- `ssn_director`, `ssn_blueprint`, `ssn_hooks`, and `ssn_memory_mcp` must never declare `.Net`.
- Only `ssn_canvas` may use `std.sys.Net`, strictly bound to `127.0.0.1` loopback.
- Do not add unaudited `tls` or `http.tls` dependencies.

## 3. Ownership, Linear Types & Error Handling
- Local bindings are mutable by default (`let x = ...`); never use `let mut`.
- String slices borrow their parent; call `.clone()` before returning or storing past local scope. Never call `.to_owned()` on `str` or concatenate with `+` (use `"${a}${b}"`).
- Escape literal `$` inside strings as `$$`.
- Consume every `linear struct` (such as `bsqlite.Database` and `std.os.Fd`) on every exit path, using `defer` or explicit `catch` cleanup.
- Use `let x: Option<T> = try expr` or named error variants instead of `match try` on multi-error calls. Never swallow errors silently (`blood lint` rejects `silent_catch` and `empty_catch_swallow`).
- Fixed-size array literals `[...]` coerce to `[T]` directly; only call `.view_of()` on `Vec<T>`.
- Prefer `pub fn main() -> u8 { provide { std.sys.Host } { ... } }` over `std.os.exit` (zero FFI).

## 4. Verification & Copy Hygiene
- Always run `BLOOD_CPU=generic blood check`, `BLOOD_CPU=generic blood lint`, and `BLOOD_CPU=generic blood test --all-reaching` after edits.
- Never emit `U+2014` em dashes in prose, docs, comments, captions, or templates.
