# Claude Code Instructions

Follow all instructions, hard constraints, and post-task protocols in [`AGENTS.md`](AGENTS.md) and `.ai/` (`01-architecture.md` through `05-patterns.md`, plus any active `.ai/06-*.md` role contracts).

- Read `AGENTS.md` and `.ai/` before editing files; keep `.ai/` clean as empty placeholder shells in raw `Blueprint-Director`, and populate them during `init` in target projects.
- Run `python3 scripts/init_project.py` (which invokes `node init-project.mjs --stack py`) to compile `.claude/skills/`, `.claude/agents/` (11 `ssn-*.md` subagents), `.claude/rules/`, `.agents/hooks.json`, and `.agents/install-state.json`.
- Use the bundled `.agents/skills/ssn-*` skills (`ssn-director`, `ssn-dev`, `ssn-ship`, `ssn-security`, `ssn-canvas`, `ssn-docs`) and local `ssn-memory` MCP server (`.mcp.json`) instead of external launchers.
- Never tamper with or bypass `.agents/hooks/ssn-pre-tool.mjs`, and never spend paid video-generation credits before Stage 1 `STORY.md` and Stage 3 `storyboard_sheet.jpg` approval via `ssn-canvas` (`127.0.0.1` loopback review) or multimodal chat review unless unattended generation was explicitly requested.
