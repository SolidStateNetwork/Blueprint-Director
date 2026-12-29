## Summary & Structural Delta
- Describe what changed, which module seams were affected, and why.

## Before / After Verification Evidence
- Summarize observed command outputs before and after the change.

## Reversibility & Blast Radius
- Classification: `Two-Way Door` | `One-Way Door`
- Notes on rollback path, affected callers, or external/data impact.

## Blueprint Director Governance & Verification Checklist
- [ ] `BLOOD_CPU=generic blood check` passes with 0 errors.
- [ ] `BLOOD_CPU=generic blood lint` passes with 0 errors/warnings.
- [ ] `BLOOD_CPU=generic blood test --all-reaching` passes.
- [ ] `.blood-bin/ssn-blueprint verify` passes with 0 errors (zero legacy files, zero em dashes, zero symlinks).
- [ ] `.blood-bin/ssn-blueprint seam-audit --strict` passes.
- [ ] `.blood-bin/ssn-blueprint audit-deps-ci --strict` passes.
- [ ] No secrets, personal paths, or generated media committed under `workspace/`.
