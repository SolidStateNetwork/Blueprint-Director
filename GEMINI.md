# Gemini / Antigravity Agent Instructions

@AGENTS.md

## Additional Gemini Context Rules
- Enforce all constraints in `AGENTS.md`, initialized `.ai/` files (`01-architecture.md` through `05-patterns.md` and any active `.ai/06-*.md` role contracts), `.agents/hooks.json`, `blood-lint.json`, and bundled skills under `.agents/skills/ssn-*` (`ssn-director`, `ssn-dev`, `ssn-ship`, `ssn-security`, `ssn-canvas`, `ssn-docs`).
- Bootstrap with `./scripts/bootstrap-blood.sh` and `.blood-bin/ssn-blueprint init` to wire the 11 `.agents/agents/ssn-*.md` subagents, `.agents/stacks/blood.md` rules, and local `ssn-memory` MCP server (`.blood-bin/ssn-memory-mcp`).
- Gate paid video-generation calls behind Stage 1 `STORY.md` and Stage 3 `storyboard_sheet.jpg` approval via `.blood-bin/ssn-canvas` (`127.0.0.1` loopback review) or multimodal chat review unless unattended generation was explicitly requested.
- Keep `.ai/` clean in raw `Blueprint-Director`; in an initialized target project, populate `.ai/` on `init` and update `.ai/03-roadmap.md` and `.ai/04-decisions.md` after finishing any task.
