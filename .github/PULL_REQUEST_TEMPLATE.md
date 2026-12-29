## Summary & Structural Delta
- Describe what changed, which module seams were affected, and why.

## Before / After Verification Evidence
- Summarize observed command outputs before and after the change.

## Reversibility & Blast Radius
- Classification: `Two-Way Door` | `One-Way Door`
- Notes on rollback path, affected callers, or external/data impact.

## Blueprint Director Governance & Verification Checklist
- [ ] `node verify-governance.mjs` passes with 0 errors.
- [ ] `node --test tests/*.test.mjs` passes.
- [ ] `node .agents/skills/ssn-dev/scripts/arch-seam-audit.mjs --strict` passes.
- [ ] `python3 -B scripts/verify_blueprint.py` passes with 0 errors.
- [ ] `python3 -B -m unittest discover -s tests -p "test_*.py" -v` passes.
- [ ] No secrets, personal paths, or generated media committed under `workspace/`.
