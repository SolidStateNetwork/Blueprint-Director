---
name: ssn-ship
description: End-to-end GitHub pull request shipping workflow for pre-push verification, branch sync, structural diff and door-reversibility PR bodies, vendor-neutral CheckRun and StatusContext polling, bounded retries, squash/merge/rebase merging, and branch cleanup.
license: MIT
---

# SSN Ship Workflow

Use this skill only when the user explicitly authorizes pushing a branch, opening a pull request, or merging a pull request. Do not push or merge during local-only edits.

## Preconditions

- Confirm explicit authorization to push or merge in the current request.
- Confirm local verification passes with fresh output:
  - `BLOOD_CPU=generic blood check`
  - `BLOOD_CPU=generic blood lint`
  - `BLOOD_CPU=generic blood test --all-reaching --timeout='ssn_director.end-to-end FFmpeg/libass mastering pipeline with cache hit and share copy=90'`
  - `.blood-bin/ssn-blueprint verify`
  - `.blood-bin/ssn-blueprint seam-audit --strict`
  - `.blood-bin/ssn-blueprint audit-deps-ci --strict`
- Inspect `git status` and `git diff --stat` to ensure no unintended files, diagnostic probes, secrets, or generated media under `workspace/` are staged.

## Pull Request Body Contract (Structural Visual + Reversibility)

1. **Compact Structural Summary:** Choose the smallest visual representation that makes the behavioral change clear (call-tree diff, module/file-tree delta, or concise Mermaid diagram).
2. **Before / After Execution Evidence:** Cite concrete verification proof from Blood checks, tests, and CLI runs.
3. **Reversibility & Blast Radius:**
   - **Door Type:** **`Two-Way Door`** (trivially reversible) or **`One-Way Door`** (irreversible migration, contract break, or security boundary change).
   - **Blast Radius:** Name the exact packages, binaries, or consumer surfaces affected.

## Standard Shipping Sequence

1. **Sync with base branch:** Rebase or update cleanly onto the target default branch and re-run verification if commits changed.
2. **Preflight check:** Run `.blood-bin/ssn-blueprint pr-merge --dry-run --json` (and without `--dry-run` to confirm a clean working tree).
3. **Push branch:** Push the feature branch using explicit ref arguments without force-pushing protected branches. Never chain `git` and `gh` in a single shell command.
4. **Open PR:** Author the PR body following `.github/PULL_REQUEST_TEMPLATE.md`.
5. **Poll checks and merge:** Confirm all GitHub checks pass via `gh pr checks` before merging (`gh pr merge --squash --delete-branch`). Never bypass failing checks or merge on timeout.

## Cleanup

After a successful merge, confirm the PR state is `MERGED`, delete the merged remote/local branch, and report the PR number, merge method, door classification, check summary, and cleaned branch name.
