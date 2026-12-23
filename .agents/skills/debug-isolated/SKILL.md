---
name: debug-isolated
description: >-
  Debug local test failures (TC01-TC10) strictly within a node's 1-2 hop Blast Radius,
  adjacent JSON contracts, and failure logs without loading the entire repository.
---

# Isolated Debugging (TC01–TC10 Blast Radius Workflow)

Use this skill when one or more tests in `TC01`–`TC10` fail and you need root-cause isolation without repository-wide context sprawl.

## Procedure

1. **Map Failure to Owning Node**
   Identify which test cluster failed (`tc_cluster_verifier_pii` for TC01–TC03, `tc_cluster_guardrails_ast` for TC04–TC07, `tc_cluster_superset_embed_drift` for TC08–TC10) and trace its `verifies` edges in `arch/graph.yaml` to the owning `ACTIVE` module node.

2. **Slice Minimal Debug Context**
   Generate the bounded context pack for that node:
   ```bash
   python tools/arch_cli.py slice <node_id> --role coder --out .agent/context_pack.md
   ```
   Do **not** open source files of unrelated or `FROZEN` modules; inspect only `EDITABLE_FILES`, `FROZEN_INTERFACES` (JSON contracts + examples), `MANDATORY_SECURITY_GATES`, and the failing test log.

3. **Reproduce the Single Failing Case**
   Run only the failing test node to capture exact assertion/traceback output:
   ```bash
   pytest <test_file> -k "<test_name>" -vv
   ```

4. **Isolate Root Cause Against Contract & Gate**
   Determine whether the failure stems from:
   - Contract mismatch against `contracts/*.schema.json` (fix the `ACTIVE` producer/consumer, never weaken the contract silently).
   - Security gate violation (`gate_zero_pii`, `gate_sqlglot_ast`, `gate_readonly_db`, `gate_rls_csp_embed`).
   - Undeclared dependency or missing path reported by `arch verify`.

5. **Fix Within Scope & Verify**
   Apply the minimal fix inside `EDITABLE_FILES`, then verify:
   ```bash
   pytest <required_test_paths>
   python tools/arch_cli.py guard
   python tools/arch_cli.py verify
   ```
   Escalate to the user if root cause lies inside a `FROZEN` node or after 2 unsuccessful fix attempts.
