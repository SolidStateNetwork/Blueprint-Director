---
name: ssn-dev
description: Engineering workflow for repository mapping, proportional L0-L3 planning, Socratic frontier interviews, architecture seam auditing, TDD red-green-refactor, scientific root-cause debugging, brownfield onboarding with ssn-spec-miner, contract-first interfaces, blast-radius diff review, worktree merge-tree conflict boards, and skill routing evaluation.
license: MIT
---

# SSN Engineering Workflow

Use this skill for code changes, refactors, bug diagnosis, brownfield onboarding, architecture seam audits, pure-state prototyping, diff reviews, and multi-worktree coordination in Pure Blood workspaces.

## 1. Repository Orientation & Ubiquitous Domain Language

Start read-only before changing files:

```bash
.blood-bin/ssn-blueprint repo-map --json
.blood-bin/ssn-blueprint seam-audit --strict
```

- **Brownfield Onboarding:** Pair `ssn-spec-miner` with `ssn-blueprint repo-map` and `ssn-blueprint seam-audit` to extract live entrypoints, capability ceilings, dependency seams, and runtime invariants before populating `.ai/01-architecture.md` through `.ai/05-patterns.md`.
- **Domain Glossary & Rejected-Scope Ledger:** Read `.ai/06-domain-glossary.md` (when present) plus `.ai/01-architecture.md` and `.ai/04-decisions.md`. Enforce canonical domain terms consistently and record ADRs in `.ai/04-decisions.md` only when a choice is hard to reverse, non-obvious without context, and born of a genuine trade-off.

## 2. Proportional L0-L3 Planning & Socratic Frontier Interviews

- **L0 Discovery (read-only):** Answer questions, trace call paths, and cite exact files and line numbers without mutating disk.
- **L1 Local Change:** Single module, settled contract, low risk. State the edit and verification command inline.
- **L2 Multi-File Feature or Fix:** Run a Socratic Frontier Interview when trade-offs branch, then decompose work into end-to-end tracer-bullet vertical slices with explicit `blocked_by` DAG edges.
- **L3 Architectural or Wide Refactor:** Evaluate candidate module seams via `ssn-architect` (3-constraint parallel interface competition). Preview risky state machines or UI layouts in `.blood-bin/ssn-canvas` before committing production interfaces.

## 3. Deep Modules & Contract-First Seams

Design deep Blood modules that hide substantial complexity behind narrow public entrypoints (`<= 300` lines per `.blood` file, explicit least-privilege `caps` in `package.blood`). Verify cycle freedom (Tarjan SCC) and capability isolation with `.blood-bin/ssn-blueprint seam-audit --strict`.

## 4. Public-Seam TDD & 5-Gate Scientific Bug Diagnosis

1. **Vertical-Slice TDD:** Assert independent expected values through public seams (`Red -> Green -> Refactor`) using Blood's built-in `test "..." { ... }` blocks and `BLOOD_CPU=generic blood test --all-reaching`.
2. **5-Gate Scientific Bug Loop:**
   - **Gate 1 (Observed Red Command):** Reproduce the exact symptom deterministically before editing.
   - **Gate 2 (Load-Bearing Minimization):** Strip inputs and steps until removing any remaining element turns the loop green.
   - **Gate 3 (Ranked Falsifiable Predictions):** State 3 to 5 ranked hypotheses.
   - **Gate 4 (Single-Variable Tagged Probes):** Test one variable at a time and strip temporary probes before committing.
   - **Gate 5 (Public-Seam Lock):** Convert the minimal repro into a permanent Blood test at the public seam.

## 5. Diff Review, Worktrees, Routing & Environment Retro

```bash
.blood-bin/ssn-blueprint diff-review --json
.blood-bin/ssn-blueprint worktree-board --board --strict
.blood-bin/ssn-blueprint eval-routing
```

- **Dual-Axis Review (`ssn-code-reviewer`):** Keep **Axis 1 (Spec & Scope Conformance)** and **Axis 2 (Standards, Seams & Failure Safety)** separate without cross-ranking.
- **Delegation Completion Contract:** Any delegating agent owns collection, verification, and synthesis. Subagent reports must cite modified files, fresh command outputs, open risks, and interface changes.
- **Post-Session Environment Retro:** Convert recurring friction into deterministic checks in `.blood-bin/ssn-blueprint verify`, `seam-audit`, or Blood tests rather than bloating `AGENTS.md`.

## Companion References

- [workflows.md](./references/workflows.md) - L0-L3 matrix, Socratic frontier protocol, 5-gate bug loop, expand-contract refactors, prototyping, and environment retro
