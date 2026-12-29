# Claude Code Instructions

Follow all instructions, hard constraints, and post-task protocols in [`AGENTS.md`](AGENTS.md) and `.ai/` (`01-architecture.md` through `05-patterns.md`, plus any active `.ai/06-*.md` role contracts).

- Read `AGENTS.md` and `.ai/` before editing files; keep `.ai/` clean as empty placeholder shells in raw `Blueprint-Director`, and populate them during `init` in target projects.
- Run `./scripts/bootstrap-blood.sh` then `.blood-bin/ssn-blueprint init` to compile `.claude/skills/`, `.claude/agents/` (11 `ssn-*.md` subagents), `.claude/rules/`, `.claude/settings.json`, and `.agents/install-state.json`.
- Use the bundled `.agents/skills/ssn-*` skills (`ssn-director`, `ssn-dev`, `ssn-ship`, `ssn-security`, `ssn-canvas`, `ssn-docs`) and local `ssn-memory` MCP server (`.blood-bin/ssn-memory-mcp` via `.mcp.json`) instead of external launchers.
- Never tamper with or bypass `.agents/hooks.json`, `blood-lint.json`, or `.blood-bin/ssn-hooks`, and never spend paid video-generation credits before Stage 1 `STORY.md` and Stage 3 `storyboard_sheet.jpg` approval via `.blood-bin/ssn-canvas` (`127.0.0.1` loopback review) or multimodal chat review unless unattended generation was explicitly requested.
