# Blueprint: Director

[![Blueprint Director CI](https://github.com/SolidStateNetwork/Blueprint-Director/actions/workflows/ci.yml/badge.svg)](https://github.com/SolidStateNetwork/Blueprint-Director/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](scripts/init_project.py)
[![Node.js](https://img.shields.io/badge/Node.js-22%2B-339933?logo=node.js&logoColor=white)](init-project.mjs)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-6.1%2B%20(libass)-007808?logo=ffmpeg&logoColor=white)](scripts/init_project.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)]()

Cross-platform multi-agent project template combining **Blueprint v3** governance (shield hooks, local `ssn-memory` MCP, 11 compiled subagents, and 6 bundled `ssn-*` skills) with the **`ssn-director` v2.1** pipeline for coherent multi-shot narrative video directing, continuity QA, FFmpeg mastering, and multi-episode Series Vault archival.

---

## Quickstart

1. Click **Use this template** > **Create a new repository** on GitHub and clone your copy.
2. Run the bootstrap scripts and toolchain doctors:
   ```bash
   node init-project.mjs --stack py
   python3 scripts/init_project.py
   node init-project.mjs --doctor
   python3 scripts/init_project.py --doctor
   ```
   *(Running `python3 scripts/init_project.py` alone also creates `.env`, scaffolds `workspace/{inbox,media,out}`, invokes `node init-project.mjs --stack py`, and chains Git `pre-commit` hooks. On Windows install FFmpeg via `winget install Gyan.FFmpeg`; on macOS via `brew install ffmpeg`; on Debian/Ubuntu via `sudo apt install ffmpeg fonts-liberation2 fonts-freefont-ttf`.)*
3. Open the repository in your AI coding agent and type in chat:
   ```text
   init
   ```
   *(Or include your brief directly: `init: 9:16 noir short-film series, 6 shots per episode, studio drop-in via workspace/inbox/`)*
4. Or initialize a story workspace directly:
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py init \
     --slug pilot-reel --aspect 9:16 --shots 6
   ```

---

## How it works

### Multi-Agent Entrypoints & Blueprint v3 Architecture

```mermaid
flowchart LR
  subgraph Entrypoints["Agent Entrypoints (Zero Symlinks)"]
    OC["opencode.json (OpenCode)"]
    GM["GEMINI.md (Antigravity / Gemini)"]
    CL["CLAUDE.md (Claude Code)"]
    CR[".cursor/rules/*.mdc (Cursor)"]
    CP[".github/copilot-instructions.md (Copilot)"]
  end

  AG["AGENTS.md (Rules, Credit Guard, Init)"]

  subgraph V3["Blueprint v3 Core (Zero External Packages)"]
    HK[".agents/hooks.json (Shield, Lifecycle, PreToolUse)"]
    MC[".agents/mcp/ssn-memory-mcp.mjs (node:sqlite FTS5)"]
    SB[".agents/agents/ssn-*.md (11 Subagents)"]
    SK[".agents/skills/ (6 Bundled ssn-* Skills)"]
    AI[".ai/ Memory Bank (01-architecture..05-patterns)"]
  end

  OC & GM & CL & CR & CP --> AG
  AG --> HK
  AG --> MC
  AG --> SB
  AG --> SK
  AG --> AI
```

### 8-Stage Frames-First Continuity & Mastering Pipeline

```mermaid
flowchart LR
  S0["Stage 0: Series Vault and Aspect Lock"] --> S1["Stage 1: Causal STORY.md"]
  S1 --> G1["ssn-canvas Review (127.0.0.1 Loopback)"]
  G1 --> S2["Stage 2: Character and Location Sheets"]
  S2 --> S3["Stage 3: storyboard_sheet.jpg"]
  S3 --> G2["ssn-canvas Sign-Off Gate (Paid Credits)"]
  G2 --> S4["Stage 4: validate-prompt (Delta-Motion)"]
  S4 --> S5["Stage 5: scdet, Audio and Color QA"]
  S5 --> S6["Stage 6: Ducking, Captions, Dual Export"]
  S6 --> S7["Stage 7: Series Vault Archive"]
```

---

## Blueprint v3 governance, hooks, subagents & `ssn-memory` MCP

Every tool call, skill invocation, and documentation edit runs under zero-dependency local infrastructure built on Node.js 22+ stdlib and Python 3.12+ stdlib:

- **Shield & lifecycle hooks (`.agents/hooks.json`):** `ssn-pre-tool.mjs` enforces PreToolUse safety guards (blocking destructive commands, secret leaks, and tampered hooks), while `ssn-lifecycle.mjs` manages SessionStart and Stop checks over `ssn-hook-protocol.mjs`.
- **Local `ssn-memory` MCP server (`.agents/mcp/ssn-memory-mcp.mjs`):** Persists searchable project memory in `.ai/.local/` using built-in `node:sqlite` with FTS5 indexing, zero network calls, and zero external launchers.
- **11 compiled subagents (`.agents/agents/ssn-*.md`):** `ssn-architect`, `ssn-build-fixer`, `ssn-code-reviewer`, `ssn-explorer`, `ssn-finding-reporter`, `ssn-finding-verifier`, `ssn-planner`, `ssn-product-skeptic`, `ssn-security-reviewer`, `ssn-spec-miner`, and `ssn-tdd-guide`, projected into every supported harness by `node init-project.mjs --stack py`.
- **6 bundled skills (`.agents/skills/`):**
  - `ssn-director`: 8-stage multi-shot narrative video directing, prompt validation, QA, FFmpeg mastering, and Series Vault archival.
  - `ssn-dev`: Architecture seam auditing (`arch-seam-audit.mjs`), routing evaluation (`eval-routing.mjs`), and worktree coordination (`worktree-board.mjs`).
  - `ssn-ship`: `Two-Way` vs `One-Way Door` shipping, rollback, and verification discipline.
  - `ssn-security`: Supply-chain, dependency, and GitHub Actions SHA-pin auditing (`audit-deps-ci.mjs`).
  - `ssn-canvas`: Offline `127.0.0.1` loopback HTML/Markdown review server (`canvas-cli.mjs`) for structured human sign-off.
  - `ssn-docs`: Documentation structure, Mermaid hygiene, and README craft checks.
- **Standalone role packs (`.agents/roles/`):** Opt into `.ai/06-*.md` role contracts with `node init-project.mjs --stack py --role <developer|architect|founder|pentest>`.

---

## What `ssn-director` v2.1 solves

Generative video models drift on faces, wardrobe, lighting, and story causality when prompts run back-to-back without locks. `ssn-director` enforces structure with Python stdlib and FFmpeg:

- **Frames-first identity lock & `ssn-canvas` loopback approval gate:** Present Stage 1 `STORY.md` and Stage 3 numbered `storyboard_sheet.jpg` through the offline `127.0.0.1` `ssn-canvas` review server (`node .agents/skills/ssn-canvas/scripts/canvas-cli.mjs open <STORY.md|storyboard-preview.html> --port 4517 --json` and `await --port 4517 --json`) or multimodal chat review before spending paid video credits.
- **7-rule Delta-Motion prompt compiler (`validate-prompt`):** Rejects missing single-shot locks, deprecated angle-bracket tags, visual negations, hype buzzwords (`4K`, `8K`, `masterpiece`), conflicting camera moves, token dilution (`> 120` non-dialogue words), and missing audio stop cues (`No background music.`).
- **Automated clip QA (`probe-and-extract`):** Detects unintended internal jump cuts via `scdet`, measures loudness/silence/clipping via `volumedetect` (`--expect-speech`, short-circuiting on audio-less clips), detects luma/saturation drift against `--ref-image` via `signalstats`, renders a 5-frame `qa_strip`, and registers clean takes in `project.json`.
- **Take registry & hash-cached re-cuts (`assemble`):** Re-roll one shot and re-run `assemble` without `--clips`; untouched shots load directly from `norm/seg_XX.meta.json` (keyed by fingerprint, dimensions, FPS, trim, audio flags, and `eq_filter`).
- **Broadcast-style audio mastering:** Dynamic `sidechaincompress` music ducking (`--duck-music` default ON, `--music-unducked-db -8.5`, `--no-duck-music` flat fallback), smooth `80ms` `qsin` edge fades, speech-safe `--cut-on-action` (`--speech-guard-db -28`), optional `--color-match` and `--film-grain`, and EBU R128 `loudnorm`.
- **Deterministic typography (`$0` API cost):** UTF-8 `libass` brand end-cards (`render-end-card`, `#RRGGBB` to BGR conversion) and vertical `9:16` Safe-Zone subtitles (`render-captions`, `MarginL=84, MarginR=130, MarginV=340`, `.srt` + `.ass` + optional burn-in).
- **Automatic dual export:** Produces both full `1080p` `final_story.mp4` and an inline-playable `final_share.mp4` (`<= 14.5 MiB` via fast copy or targeted `720p` H.264 transcode).
- **Persistent Series Vault (`archive-episode`, `init --from-series`):** Copies approved master sheets, plates, props, theme audio, `STORY.md`, `SERIES_BIBLE.md`, and the final cliffhanger frame under `workspace/out/series/<series>/` so sequels survive temporary media cleanup and lock aspect ratio plus FPS.

---

## Supported AI agents

| Agent | Entrypoint | Skills, Subagents & MCP Wiring |
| :--- | :--- | :--- |
| **OpenCode** | `opencode.json` + `AGENTS.md` | Loads `AGENTS.md`, `.ai/*.md`, `.agents/skills/`, and local `ssn-memory` MCP |
| **Antigravity / Gemini CLI** | `GEMINI.md` (`@AGENTS.md`) | Imports `AGENTS.md`, enforces `.ai/`, `.agents/hooks.json`, and reads `.agents/skills/` |
| **Claude Code** | `CLAUDE.md` + `.mcp.json` | Reads compiled `.claude/skills/`, `.claude/agents/`, `.claude/rules/`, and local `ssn-memory` MCP |
| **Cursor** | `.cursor/rules/*.mdc` + `.cursor/mcp.json` | Always-on governance/craft rules, compiled Python rules, and local `ssn-memory` MCP |
| **OpenAI Codex** | `AGENTS.md` | Reads root `AGENTS.md`, compiled `.codex/` projections, and `.agents/skills/` |
| **GitHub Copilot** | `.github/copilot-instructions.md` + `.vscode/mcp.json` | Loads `AGENTS.md`, compiled `.github/instructions/`, and VS Code `ssn-memory` MCP |

---

## Compatible media workflows

The Python and Node scripts handle governance, story structure, prompt validation, loopback sign-off, QA, mastering, captions, and archival with zero API calls. Pair them with any media generation workflow:

- **Connected MCP servers or native agent tools:** Generate stills, video clips, and music directly inside your agent session and save verified files under `workspace/media/` or `workspace/inbox/`.
- **Manual studio drop-in (`workspace/inbox/`):** Export clips from Google Flow, Runway, Kling, Higgsfield, Veo / Gemini Omni, Midjourney, Nano Banana, Lyria, Udio, or Suno, drop them into `workspace/inbox/`, and let your agent run QA, cuts, ducking, captions, end-cards, and archival.

---

## CLI subcommand reference

All media commands live in `.agents/skills/ssn-director/scripts/ssn_director_media.py` (default workspace `./workspace`, override with `--workspace-root` or `SSN_DIRECTOR_WORKSPACE`):

| Subcommand | Purpose |
| :--- | :--- |
| `init` | Create `project.json` and `STORY.md` (standalone `--aspect 9:16\|16:9` or sequel `--from-series <slug>`) |
| `storyboard-sheet` | Render numbered contact sheet JPEG (`storyboard_sheet.jpg`, `N=1` or `N>=2`) with aspect checks |
| `validate-prompt` | Check a video prompt against 7 continuity rules (exit `0` pass, exit `2` with `rewrite_hints`) |
| `probe-and-extract` | Run `ffprobe`, `scdet` sub-cut check, `volumedetect` Audio QA, `signalstats` color drift, 5-frame QA strip, and take registration |
| `render-end-card` | Render deterministic UTF-8 brand end-card PNG (`--headline`, optional `--subheadline`, `--cta`, hex colors) |
| `render-captions` | Generate `captions.srt` + Safe-Zone `captions.ass` (and optional `--burn-into` `final_captioned.mp4`) |
| `assemble` | Master `final_story.mp4` (`1080p`) + `final_share.mp4` (`<= 14.5 MiB`) from take registry or `--clips` |
| `archive-episode` | Freeze assets, `STORY.md`, `SERIES_BIBLE.md`, `INDEX.md`, and cliffhanger frame in Series Vault |
| `list-series` | List archived series in `workspace/out/series/` |
| `show-series` | Return JSON metadata and frozen asset paths for one archived series |

---

## Repository structure

| Path | Purpose |
| :--- | :--- |
| [`AGENTS.md`](AGENTS.md) | Shared Blueprint v3 + Director governance, credit guard, and `init` protocol |
| [`CLAUDE.md`](CLAUDE.md), [`GEMINI.md`](GEMINI.md), [`opencode.json`](opencode.json) | Harness-specific entrypoints (zero symlinks) |
| [`init-project.mjs`](init-project.mjs), [`verify-governance.mjs`](verify-governance.mjs) | Blueprint v3 harness compiler, doctor, `--clean`, and Node governance verifier |
| [`.agents/hooks.json`](.agents/hooks.json), [`.agents/mcp/ssn-memory-mcp.mjs`](.agents/mcp/ssn-memory-mcp.mjs) | Shield/lifecycle hook config and local `node:sqlite` FTS5 memory MCP server |
| [`.agents/agents/`](.agents/agents/), [`.agents/lib/`](.agents/lib/) | 11 subagent specs and 11 shared zero-dependency Node runtime modules |
| [`.agents/skills/`](.agents/skills/) | 6 bundled skills: `ssn-director`, `ssn-dev`, `ssn-ship`, `ssn-security`, `ssn-canvas`, `ssn-docs` |
| [`.agents/skills/ssn-director/scripts/`](.agents/skills/ssn-director/scripts/) | `ssn_director_media.py`, `ssn_series_vault.py`, `ssn_director_titles.py` (Python stdlib + FFmpeg) |
| [`scripts/init_project.py`](scripts/init_project.py) | Cross-platform workspace setup, `node init-project.mjs --stack py` orchestration, pre-commit chaining, and FFmpeg `--doctor` |
| [`scripts/verify_blueprint.py`](scripts/verify_blueprint.py) | Python integrity verifier: required files, JSON, bundled skills, secrets, internal tokens, em dashes, links, and line caps |
| [`tests/`](tests/) | Node governance/hook/memory/skill suites plus Python unit and live FFmpeg/libass tests |
| [`.ai/`](.ai/) | Empty-until-init architecture, rules, roadmap, ADR, and pattern templates |
| [`workspace/inbox/`](workspace/inbox/) | Gitignored drop-in folder for source sheets, clips, and audio tracks |

---

## Verification & license

Run before opening a pull request:

```bash
node verify-governance.mjs
node --test tests/*.test.mjs
node .agents/skills/ssn-dev/scripts/arch-seam-audit.mjs --strict
node .agents/skills/ssn-dev/scripts/eval-routing.mjs
node .agents/skills/ssn-security/scripts/audit-deps-ci.mjs --strict
python3 -B scripts/verify_blueprint.py
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs the Node and Python governance gates, seam audit, routing evaluation, security audit, toolchain doctors, Node test suites, and the full Python + live FFmpeg/`libass` mastering suite on `ubuntu-latest`.

Released under the [MIT License](LICENSE).
