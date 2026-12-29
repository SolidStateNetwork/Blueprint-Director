# Gemini / Antigravity Agent Instructions

@AGENTS.md

## Additional Gemini Context Rules
- Enforce all constraints in `AGENTS.md`, initialized `.ai/` files (`01-architecture.md` through `05-patterns.md` and any active `.ai/06-*.md` role contracts), `.agents/hooks.json`, and bundled skills under `.agents/skills/ssn-*` (`ssn-director`, `ssn-dev`, `ssn-ship`, `ssn-security`, `ssn-canvas`, `ssn-docs`).
- Bootstrap with `python3 scripts/init_project.py` (invokes `node init-project.mjs --stack py`) to wire the 11 `.agents/agents/ssn-*.md` subagents, Python stack rules, and local `ssn-memory` MCP server.
- Gate paid video-generation calls behind Stage 1 `STORY.md` and Stage 3 `storyboard_sheet.jpg` approval via `ssn-canvas` (`127.0.0.1` loopback review) or multimodal chat review unless unattended generation was explicitly requested.
- Keep `.ai/` clean in raw `Blueprint-Director`; in an initialized target project, populate `.ai/` on `init` and update `.ai/03-roadmap.md` and `.ai/04-decisions.md` after finishing any task.
