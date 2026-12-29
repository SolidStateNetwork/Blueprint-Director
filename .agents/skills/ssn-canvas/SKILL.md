---
name: ssn-canvas
description: "Offline loopback human review, annotation canvas, and zero-CDN interactive SVG architecture and PR-delta diagram renderer for plans, UX.md, DESIGN.md, and HTML mockups."
license: MIT
---

# SSN Offline Review, Annotation & Diagram Canvas

Launch a 100% offline `127.0.0.1` loopback review surface for Markdown plans (`.ai/` specs, `STORY.md`), local HTML mockups (`storyboard-preview.html`), and `.diagram.json` / `.diagram.md` architecture specs, or compile `< 35 KiB` zero-CDN interactive SVG/HTML diagrams directly via the native Blood `ssn-canvas` binary (`std.sys.Net`, zero `pkg/tls`).

## 1. CLI Workflow

```bash
.blood-bin/ssn-canvas render ./system.diagram.json --out ./system.html --json
.blood-bin/ssn-canvas open ./STORY.md --port 4517 --foreground --json
.blood-bin/ssn-canvas await --port 4517 --timeout 120000 --json
.blood-bin/ssn-canvas pending --port 4517 --json
.blood-bin/ssn-canvas stop --port 4517 --json
```

### Supported Commands

- `render <spec-file> [--out <file.html|file.svg>]`: compile a JSON or arrow-line Markdown diagram spec into a `< 35 KiB` offline HTML viewer or standalone `.svg`.
- `open` / `serve <file> [--port 4517] [--foreground] [--state-dir dir] [--dry-run]`: start the loopback review server for `.md` or `.html` targets.
- `await`: poll `/api/await` and acknowledge delivered feedback via `/api/ack`.
- `pending` / `stop`: inspect queued notes or shut down the loopback server cleanly.

## 2. Security & Offline Guarantees

1. **Loopback-only binding & DNS-rebinding defense**: binds strictly to `127.0.0.1` (`Ipv4Addr { addr: 0x7f00_0001u32 }`) and validates `Host` (`421`) and `Origin` (`403`) headers against loopback allowlists.
2. **Strict offline Content Security Policy**: serves HTML with `default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`, zero external scripts, fonts, logos, or network calls.
3. **Symlink-safe reads**: rejects symlinks, non-regular files, and payloads above 8 MiB via `lstat` and `read_regular_bounded_nofollow`.
