# Blueprint: Director (100% Pure Blood)

Multi-harness AI governance and 8-stage video production blueprint built in **100% Pure Blood (`v0.0.26`)**. Every CLI tool, verifier, hook binary, `bsqlite` memory MCP server, loopback review canvas, and FFmpeg/libass mastering pipeline compiles natively to `.blood-bin/` with zero Python, Rust, or Node.js code.

## Requirements

- Linux (`x86_64` / `arm64`), macOS (`arm64`), or Windows (`x86_64`)
- `clang` (>= 16) for Blood native linking
- `git`
- `ffmpeg` and `ffprobe` compiled with `libx264`, `aac`, `libass`, `scdet`, `volumedetect`, `signalstats`, `loudnorm`, `sidechaincompress`, `drawtext`, and `xstack`
- Typography fonts for deterministic end-cards and captions (`fonts-liberation2`, `fonts-freefont-ttf` on Ubuntu/Debian)

## Quick Start

```bash
# 1. Install SHA-256-verified Blood v0.0.26 and build all 5 native binaries into .blood-bin/
./scripts/bootstrap-blood.sh

# 2. Verify toolchain, governance, seams, routing, and security gates
.blood-bin/ssn-blueprint doctor --json
.blood-bin/ssn-blueprint verify
.blood-bin/ssn-blueprint seam-audit --strict
.blood-bin/ssn-blueprint eval-routing
.blood-bin/ssn-blueprint audit-deps-ci --strict

# 3. Initialize a target project (creates .env, workspace/, harness projections, and pre-commit hook)
.blood-bin/ssn-blueprint init --role developer
```

On Windows PowerShell, use `scripts/bootstrap-blood.ps1` instead of `./scripts/bootstrap-blood.sh`.

## Workspace Packages

| Package | Binary | Capabilities | Purpose |
| :--- | :--- | :--- | :--- |
| `packages/ssn_common` | (library) | `.Fs, .Env, .Stdio, .Clock` | Path confinement, symlink checks, hygiene scanners, strict YAML/JSON parsers |
| `packages/ssn_director` | `.blood-bin/ssn-director` | `.Fs, .Process, .Env, .Stdio, .Clock` | 8-stage `ssn-director` v2.1 FFmpeg/libass pipeline, prompt compiler, Series Vault |
| `packages/ssn_blueprint` | `.blood-bin/ssn-blueprint` | `.Fs, .Process, .Env, .Stdio, .Clock` | `init`, `clean`, `repair`, `doctor`, `verify`, `seam-audit`, `audit-deps-ci`, `eval-routing` |
| `packages/ssn_hooks` | `.blood-bin/ssn-hooks` | `.Fs, .Process, .Env, .Stdio, .Clock` | `PreToolUse`, `SessionStart`, and `Stop` guardrails (Antigravity + Claude protocols) |
| `packages/ssn_memory_mcp` | `.blood-bin/ssn-memory-mcp` | `.Fs, .Env, .Stdio, .Clock` | `bsqlite`-backed `.ai/.local/memory.sqlite` stdio JSON-RPC 2.0 MCP server with BM25F |
| `packages/ssn_canvas` | `.blood-bin/ssn-canvas` | `.Fs, .Net, .Process, .Env, .Stdio, .Clock` | `127.0.0.1` loopback human sign-off server and zero-CDN SVG/HTML diagram renderer |

## Directory Layout

- `workspace.blood`, `blood-lint.json`, `.blood-version`: pinned Blood workspace, lint lexicon, and SHA-256 toolchain digests
- `packages/`: 6 native Blood packages (`<= 300` lines per `.blood` file)
- `scripts/bootstrap-blood.sh`, `scripts/bootstrap-blood.ps1`: minimal toolchain bootstrap and binary build scripts
- `.agents/`: `hooks.json`, `stacks/blood.md`, `roles/`, 11 `agents/ssn-*.md`, and 6 `skills/ssn-*`
- `.ai/`: empty project contract placeholders (`01-architecture.md` through `05-patterns.md`) populated on `init`
- `.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, `opencode.json`: local MCP wiring to `.blood-bin/ssn-memory-mcp`

## Verification Commands

| Check | Command |
| :--- | :--- |
| Typecheck & ownership | `BLOOD_CPU=generic blood check` |
| Lint & style lexicon | `BLOOD_CPU=generic blood lint` |
| Full test suite | `BLOOD_CPU=generic blood test --all-reaching --timeout='ssn_director.end-to-end FFmpeg/libass mastering pipeline with cache hit and share copy=90'` |
| Governance gate | `.blood-bin/ssn-blueprint verify` |
| Seam & capability audit | `.blood-bin/ssn-blueprint seam-audit --strict` |
| Skill routing eval | `.blood-bin/ssn-blueprint eval-routing` |
| Supply-chain & CI audit | `.blood-bin/ssn-blueprint audit-deps-ci --strict` |
| Clean generated projections | `.blood-bin/ssn-blueprint clean --json` |

## License

MIT. See [LICENSE](LICENSE).
