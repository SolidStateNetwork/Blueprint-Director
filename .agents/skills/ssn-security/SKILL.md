---
name: ssn-security
description: Security audit and hardening for secure defaults, diff-focused vulnerability review, auth and input validation, cryptography hygiene, property-based testing, false-positive filtering, supply-chain lockfile dependencies, and GitHub Actions pull_request_target SHA pinning.
license: MIT
---

# SSN Security Audit and Hardening

Use this skill when modifying authentication, authorization, cryptography, command execution, file I/O, untrusted input parsing, dependencies, `package.blood` capabilities, or GitHub Actions workflows.

## 1. Secure Defaults and Input Boundaries

- Fail closed on malformed, missing, oversized, or ambiguous input.
- Use array-form process spawning via `std.sys.Process.run(std.sys.Command { ... })`; avoid shell interpolation of untrusted data.
- Validate paths before reading or writing: resolve against the allowed root, reject traversal (`..`), and reject symbolic links on sensitive targets.
- Use parameterized queries for `bsqlite` (`exec_params`, `query_params`); never concatenate untrusted strings into SQL.
- Keep secrets strictly in environment variables or untracked `.env` files. Never print, commit, or embed credentials in logs or tests.

## 2. Diff-Focused Security Audit

Prioritize the attack surface touched by the current diff:

1. Entrypoints: CLI flags, loopback HTTP handlers (`ssn_canvas`), stdio MCP tools (`ssn_memory_mcp`), hooks (`ssn_hooks`), and file parsers.
2. Trust boundaries: user input, repository files, git metadata, external API responses, and CI event payloads.
3. Privilege transitions: `package.blood` `caps` declarations, file writes, deletions, process launches, GitHub write tokens, and credential persistence.
4. Cryptography: prefer `std.crypto.Sha256` and verified standard primitives. Never implement custom ciphers or import unaudited `tls`/`http.tls` packages.

## 3. Property-Based Testing for Security Invariants

For parsers, validators, path normalizers, and access-control logic, test invariants across edge cases:

- Empty strings, max-length payloads, control characters, bidi overrides, null bytes, and duplicate JSON object keys.
- Case variants, trailing slashes, encoded separators, and relative parent escapes.
- Idempotence and round-trip stability on canonicalized identifiers.

## 4. False-Positive Filtering

Before reporting a security issue, verify reachability and exploitability:

- Trace whether untrusted input actually reaches the sink without prior validation.
- Distinguish test fixtures, documentation examples, and intentionally dead strings from executable paths.
- Keep blocking findings when disproof is uncertain; explain exact exploit preconditions and concrete remediation.

## 5. Supply-Chain and CI Action Hardening

Run the native Blood dependency and GitHub Actions auditor:

```bash
.blood-bin/ssn-blueprint audit-deps-ci --strict
```

Key checks performed:

- `.blood-version` pins `BLOOD_VERSION` and 4 platform 64-hex SHA-256 digests.
- Every `packages/*/package.blood` declares explicit least-privilege `caps` and bans unaudited `tls` / `http.tls` dependencies.
- `pull_request_target` jobs never check out untrusted pull request head SHAs.
- GitHub Actions `uses:` references are pinned to 40-hex commit SHAs with explicit `permissions:`.
