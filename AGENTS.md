# Project Operations & AI Governance

## 0. Quick-init trigger (`init` in chat)
When the user starts a session by typing `init` (or `init: <project description>`):
1. **Never overwrite `AGENTS.md`** (do not replace this file with a generic `/init` summary).
2. Check if `.env`, `.agents/install-state.json`, and `workspace/inbox` exist; if any is missing, run `python3 scripts/init_project.py` (which creates `.env` from `.env.example`, scaffolds `workspace/{inbox,media,out}`, invokes `node init-project.mjs --stack py` to compile the 11 subagents, Python stack rules, `.claude/skills/` mirror, and `.agents/install-state.json`, and chains the Git `pre-commit` hooks). Pass `node init-project.mjs --stack py --role <developer|architect|founder|pentest>` when specialized `.ai/06-*.md` role contracts are requested.
3. If no project description was provided, ask 3 short questions:
   1. Story or series format and immutable aspect ratio (`9:16` vertical or `16:9` horizontal).
   2. Media generation workflow (connected image/video/music MCP tools, native agent media tools, SDK scripts, or manual studio drop-in via `workspace/inbox/`).
   3. Visual/brand direction and optional end-card CTA text.
   Once answered (or provided inline after `init:`), populate `.ai/01-architecture.md` through `.ai/05-patterns.md` (and any active `.ai/06-*.md` role contracts).

## 1. Core mandate & standalone role packs
Before modifying any file, read `.ai/01-architecture.md` through `.ai/05-patterns.md` (and any active `.ai/06-*.md` role contracts). In the raw `Blueprint-Director` template these `.ai/01..05-*.md` files remain empty 3-line placeholders; once initialized in a target project, treat them as binding project contracts.

Load [`.agents/skills/ssn-director/SKILL.md`](.agents/skills/ssn-director/SKILL.md) whenever planning, validating prompts, extracting QA frames, cutting, captioning, mastering, or archiving multi-shot narrative videos (`2+` connected shots) or serialized episodes.

## 2. Hard constraints
- **Zero unapproved dependencies:** Bundled tooling uses Node.js 22+ stdlib, Python 3.12+ stdlib, and system `ffmpeg`/`ffprobe` only. Never install external packages or third-party skills without explicit user confirmation and a 3-gate ADR entry in `.ai/04-decisions.md`.
- **Credit guard (Frames-First + `ssn-canvas` loopback approval):** Present Stage 1 `STORY.md` and Stage 3 consolidated `storyboard_sheet.jpg` for human sign-off via the offline `127.0.0.1` `ssn-canvas` loopback review server (`node .agents/skills/ssn-canvas/scripts/canvas-cli.mjs open <STORY.md|storyboard-preview.html> --port 4517 --json` and `await --port 4517 --json`) or multimodal chat review before spending paid video-generation credits, unless unattended production was explicitly requested.
- **Strict workspace confinement:** Keep all source assets, story manifests, segments, exports, and series archives inside `./workspace` (`$SSN_DIRECTOR_WORKSPACE`). Never traverse symlinks or read outside the workspace root.
- **Deep-module seams, hygiene, and hook integrity:** Verify module seams with `node .agents/skills/ssn-dev/scripts/arch-seam-audit.mjs --strict`. Never leave production stubs, diagnostic debug probes, or `shell=True` subprocesses. Store secrets strictly in `.env` (gitignored) and mask placeholders with `<REDACTED>` in docs. Keep cross-platform `LF` paths with zero OS symlinks. Never chain `git` and `gh` in one shell command (`&&`). Never tamper with, disable, or bypass `.agents/hooks/ssn-pre-tool.mjs`.
- **Engineering, delegation, security, and copy craft:** Use [`.agents/skills/ssn-dev/SKILL.md`](.agents/skills/ssn-dev/SKILL.md) for architecture and seam checks, [`.agents/skills/ssn-ship/SKILL.md`](.agents/skills/ssn-ship/SKILL.md) for `Two-Way` vs `One-Way Door` shipping gates, [`.agents/skills/ssn-security/SKILL.md`](.agents/skills/ssn-security/SKILL.md) (`audit-deps-ci.mjs --strict`) for supply-chain and CI hardening, [`.agents/skills/ssn-docs/SKILL.md`](.agents/skills/ssn-docs/SKILL.md) for `README.md`, and `.agents/agents/ssn-*.md` subagents for independent slices or blind verification. Never emit `U+2014` em dashes in prose, docs, `STORY.md`, captions, or end-card copy; use commas, periods, colons, or parentheses. Write concrete optical physics and visible states in image/video prompts rather than vague hype buzzwords (`4K`, `8K`, `masterpiece`, `hyper-realistic`, `seamless`, `revolutionary`).
- **Fresh verification gate:** Never claim completion without running `node verify-governance.mjs`, `node --test tests/*.test.mjs`, `python3 -B scripts/verify_blueprint.py`, and `python3 -B -m unittest discover -s tests -p "test_*.py" -v` in the current turn and observing clean output.

## 3. Mandatory post-task protocol
After completing work in an initialized target project (not the raw `Blueprint-Director` template repository itself):
1. Run `node verify-governance.mjs`, `python3 -B scripts/verify_blueprint.py`, `node .agents/skills/ssn-dev/scripts/arch-seam-audit.mjs --strict`, `node --test tests/*.test.mjs`, and `python3 -B -m unittest discover -s tests -p "test_*.py" -v`.
2. Update task state in `.ai/03-roadmap.md` and record structural, model, or brand-lock choices in `.ai/04-decisions.md`.
3. Report modified files and verified commands factually.

## 4. Project commands
- **Bootstrap workspace, mirrors, hooks, and Python rules:** `python3 scripts/init_project.py`
- **Compile multi-harness projections directly:** `node init-project.mjs --stack py`
- **Toolchain doctors (Node + FFmpeg):** `node init-project.mjs --doctor` and `python3 -B scripts/init_project.py --doctor`
- **Node & Python governance verifiers:** `node verify-governance.mjs` and `python3 -B scripts/verify_blueprint.py`
- **Node test suite:** `node --test tests/*.test.mjs`
- **Python unit & FFmpeg integration suite:** `python3 -B -m unittest discover -s tests -p "test_*.py" -v`
- **Architecture seam audit:** `node .agents/skills/ssn-dev/scripts/arch-seam-audit.mjs --strict`
- **Skill routing evaluation:** `node .agents/skills/ssn-dev/scripts/eval-routing.mjs`
- **Dependency & CI security audit:** `node .agents/skills/ssn-security/scripts/audit-deps-ci.mjs --strict`
- **Offline loopback review server (`ssn-canvas`):** `node .agents/skills/ssn-canvas/scripts/canvas-cli.mjs`
- **Director CLI help:** `python3 -B .agents/skills/ssn-director/scripts/ssn_director_media.py --help`

## 5. Dev profile
- `quick-test`: `node verify-governance.mjs`
- `full-test`: `node --test tests/*.test.mjs`
- `merge-gate`: `node verify-governance.mjs`
- `high-risk`: `verify-governance.mjs`, `init-project.mjs`, `.agents/hooks.json`, `scripts/verify_blueprint.py`, `scripts/init_project.py`, `.ai/06-roe-scope.md`, `.github/workflows/**`
- `file-limit`: `1100`
