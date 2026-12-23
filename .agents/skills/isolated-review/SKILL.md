---
name: isolated-review
description: >-
  Run a strictly read-only security and architecture review on a node using arch slice (--role reviewer),
  git diff, and SAST/SCA/pytest outputs, classifying every finding without modifying any file.
---

# Isolated Review (Read-Only Auditor Workflow)

Use this skill when auditing changes to a node before freezing or merging.

## Strict Constraint
- **READ-ONLY MODE:** You MUST NOT create, edit, delete, or format any repository source file during this review.

## Procedure

1. **Generate Reviewer Context Pack**
   Run:
   ```bash
   python tools/arch_cli.py slice <node_id> --role reviewer --out .agent/review_pack.md
   ```
   Read `.agent/review_pack.md` to inspect target `SECURITY_INVARIANTS`, 1–2 hop `BLAST_RADIUS_DOWNSTREAM`, and `GIT_DIFF`.

2. **Collect Automated Evidence (Read-Only Commands)**
   Gather or inspect outputs from:
   - `python tools/arch_cli.py guard`
   - `python tools/arch_cli.py verify`
   - `bandit -c pyproject.toml -ll -r backend tools`
   - `semgrep --config p/python --config p/owasp-top-ten --config p/security-audit --config p/secrets` (in Linux/CI)
   - `pip-audit --strict .`
   - Targeted `pytest` for the Blast Radius

3. **Audit Against Security & Boundary Invariants**
   Verify:
   - Zero edits to `FROZEN` / `IMMUTABLE_FROZEN` paths.
   - Zero `# gitleaks:allow`, `# nosec`, or `# nosemgrep` bypasses.
   - Zero PII leakage (`sample_values`, string `min`/`max`) or Jinja/`sqlExpression` exposure.
   - All downstream contracts and invariants in `BLAST_RADIUS_DOWNSTREAM` remain unbroken.

4. **Produce Structured Verdict Table**
   For every tool alert or code observation, assign exactly one status and a 1-line rationale:
   - `Confirmed`: verified defect or invariant violation with `file:line` evidence.
   - `False Positive`: proven safe with 1-line justification.
   - `Needs Human`: ambiguous risk or architecture trade-off requiring owner decision.

5. **Hand Off Without Editing**
   Return the verdict summary and stop. Do not attempt fixes in reviewer mode.
