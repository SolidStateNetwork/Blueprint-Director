# Project Operations & AI Governance

## 0. Quick-init trigger (`init` in chat)
When the user starts a session by typing `init` (or `init: <project description>`):
1. **Never overwrite `AGENTS.md`** (do not replace this file with a generic `/init` summary).
2. If `.blood-bin/ssn-blueprint` is missing, run `./scripts/bootstrap-blood.sh` (or `scripts/bootstrap-blood.ps1` on Windows) to install SHA-256-verified Blood `v0.0.26` and compile all 5 native binaries into `.blood-bin/`.
3. Check if `.env`, `.agents/install-state.json`, and `workspace/inbox` exist; if any is missing, run `.blood-bin/ssn-blueprint init` (pass `--role <developer|architect|founder|pentest|all>` when specialized `.ai/06-*.md` role contracts are requested).
4. If no project description was provided, ask 3 short questions:
   1. Story or series format and immutable aspect ratio (`9:16` vertical or `16:9` horizontal).
   2. Media generation workflow (connected image/video/music MCP tools, native agent media tools, SDK scripts, or manual studio drop-in via `workspace/inbox/`).
   3. Visual/brand direction and optional end-card CTA text.
   Once answered (or provided inline after `init:`), populate `.ai/01-architecture.md` through `.ai/05-patterns.md` (and any active `.ai/06-*.md` role contracts).

## 1. Core mandate & standalone role packs
Before modifying any file, read `.ai/01-architecture.md` through `.ai/05-patterns.md` (and any active `.ai/06-*.md` role contracts). In the raw `Blueprint-Director` template these `.ai/01..05-*.md` files remain empty 3-line placeholders; once initialized in a target project, treat them as binding project contracts.

Load [`.agents/skills/ssn-director/SKILL.md`](.agents/skills/ssn-director/SKILL.md) whenever planning, validating prompts, extracting QA frames, cutting, captioning, mastering, or archiving multi-shot narrative videos (`2+` connected shots) or serialized episodes.

## 2. Hard constraints
- **100% Pure Blood (`v0.0.26`):** Zero Python (`.py`), Rust (`.rs`), Node.js (`.mjs`/`.js`/`.cjs`/`.ts`), `Cargo.toml`, `pyproject.toml`, or `package.json` files are permitted. All tooling, verifiers, hooks, MCP servers, loopback review servers, and media mastering pipelines are native Blood binaries compiled into `.blood-bin/` (plus minimal bootstrap scripts `scripts/bootstrap-blood.sh` and `scripts/bootstrap-blood.ps1`). External Blood packages require explicit user confirmation, capability ceiling review, and a 3-gate ADR entry in `.ai/04-decisions.md`.
- **Credit guard (Frames-First + `ssn-canvas` loopback approval):** Present Stage 1 `STORY.md` and Stage 3 consolidated `storyboard_sheet.jpg` for human sign-off via the offline `127.0.0.1` `ssn-canvas` loopback review server (`.blood-bin/ssn-canvas open <STORY.md|storyboard-preview.html> --port 4517 --foreground --json` and `await --port 4517 --json`) or multimodal chat review before spending paid video-generation credits, unless unattended production was explicitly requested.
- **Strict workspace confinement:** Keep all source assets, story manifests, segments, exports, and series archives inside `./workspace` (`$SSN_DIRECTOR_WORKSPACE`). Never traverse symlinks or read outside the workspace root.
- **Capability isolation, seams, hygiene, and hook integrity:** Verify module seams and capability ceilings with `.blood-bin/ssn-blueprint seam-audit --strict`. Keep every `.blood` file `<= 300` lines, LF line endings, `//` or `///` comments only (no `/* */`), and zero OS symlinks. Never leave production stubs or diagnostic debug probes. Store secrets strictly in `.env` (gitignored) and mask placeholders with `<REDACTED>` in docs. Never chain `git` and `gh` in one shell command (`&&`). Never tamper with, disable, or bypass `.agents/hooks.json`, `blood-lint.json`, or `.blood-bin/ssn-hooks`.
- **Engineering, delegation, security, and copy craft:** Use [`.agents/skills/ssn-dev/SKILL.md`](.agents/skills/ssn-dev/SKILL.md) for architecture and seam checks, [`.agents/skills/ssn-ship/SKILL.md`](.agents/skills/ssn-ship/SKILL.md) for `Two-Way` vs `One-Way Door` shipping gates, [`.agents/skills/ssn-security/SKILL.md`](.agents/skills/ssn-security/SKILL.md) (`.blood-bin/ssn-blueprint audit-deps-ci --strict`) for supply-chain and CI hardening, [`.agents/skills/ssn-docs/SKILL.md`](.agents/skills/ssn-docs/SKILL.md) for `README.md`, and `.agents/agents/ssn-*.md` subagents for independent slices or blind verification. Never emit `U+2014` em dashes in prose, docs, `STORY.md`, captions, or end-card copy; use commas, periods, colons, or parentheses. Write concrete optical physics and visible states in image/video prompts rather than vague hype buzzwords (`4K`, `8K`, `masterpiece`, `hyper-realistic`, `seamless`, `revolutionary`).
- **Fresh verification gate:** Never claim completion without running `BLOOD_CPU=generic blood check`, `BLOOD_CPU=generic blood lint`, `BLOOD_CPU=generic blood test --all-reaching`, and `.blood-bin/ssn-blueprint verify` in the current turn and observing clean output.

## 3. Mandatory post-task protocol
After completing work in an initialized target project (not the raw `Blueprint-Director` template repository itself):
1. Run `BLOOD_CPU=generic blood check`, `BLOOD_CPU=generic blood lint`, `BLOOD_CPU=generic blood test --all-reaching`, `.blood-bin/ssn-blueprint verify`, `.blood-bin/ssn-blueprint seam-audit --strict`, and `.blood-bin/ssn-blueprint audit-deps-ci --strict`.
2. Update task state in `.ai/03-roadmap.md` and record structural, model, or brand-lock choices in `.ai/04-decisions.md`.
3. Report modified files and verified commands factually.

## 4. Project commands
- **Bootstrap Blood `v0.0.26` and build all 5 binaries:** `./scripts/bootstrap-blood.sh`
- **Initialize workspace, mirrors, hooks, and Blood rules:** `.blood-bin/ssn-blueprint init`
- **Clean generated projections (keep raw template clean):** `.blood-bin/ssn-blueprint clean`
- **Toolchain doctor (Blood, clang, git, FFmpeg):** `.blood-bin/ssn-blueprint doctor --json`
- **Check, lint, and test Blood workspace:** `BLOOD_CPU=generic blood check`, `BLOOD_CPU=generic blood lint`, `BLOOD_CPU=generic blood test --all-reaching`
- **Pure-Blood governance verifier:** `.blood-bin/ssn-blueprint verify`
- **Architecture seam & capability audit:** `.blood-bin/ssn-blueprint seam-audit --strict`
- **Skill routing evaluation:** `.blood-bin/ssn-blueprint eval-routing`
- **Dependency & CI security audit:** `.blood-bin/ssn-blueprint audit-deps-ci --strict`
- **Offline loopback review server (`ssn-canvas`):** `.blood-bin/ssn-canvas --help`
- **Director CLI help:** `.blood-bin/ssn-director --help`

## 5. Dev profile
- `quick-test`: `BLOOD_CPU=generic blood check`
- `full-test`: `BLOOD_CPU=generic blood test --all-reaching`
- `merge-gate`: `.blood-bin/ssn-blueprint verify`
- `high-risk`: `workspace.blood`, `.blood-version`, `blood-lint.json`, `.agents/hooks.json`, `scripts/bootstrap-blood.sh`, `scripts/bootstrap-blood.ps1`, `.ai/06-roe-scope.md`, `.github/workflows/**`
- `file-limit`: `300`
