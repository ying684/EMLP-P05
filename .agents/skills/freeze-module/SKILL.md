---
name: freeze-module
description: >-
  Perform controlled freezing or audited unfreezing of a module or contract node in arch/graph.yaml
  after passing pytest, arch verify, and governance checks.
---

# Freeze or Unfreeze Module (Controlled State Transition)

Use this skill when locking a verified module/contract into `FROZEN` state or performing an audited unlock back to `ACTIVE`.

## Freezing a Node (`ACTIVE` -> `FROZEN`)

1. **Verify Linked Tests Pass**
   Confirm the node has at least 1 `test_case` connected via `verifies` in `arch/graph.yaml` (required for all non-contract nodes) and run its test suite:
   ```bash
   pytest <linked_test_files>
   ```
   Do not proceed if any test fails or is skipped.

2. **Verify Architecture & Security Hygiene**
   ```bash
   python tools/arch_cli.py validate
   python tools/arch_cli.py verify
   ```

3. **Execute Freeze**
   ```bash
   python tools/arch_cli.py freeze <node_id>
   ```
   - For `contract` nodes, verify `schema_sha256` was updated in `arch/graph.yaml`.
   - Confirm a new JSON entry was appended to `arch/freeze-log.jsonl`.

4. **Confirm Lock Enforcement**
   ```bash
   python tools/arch_cli.py guard
   ```

## Unfreezing a Node (`FROZEN` / `IMMUTABLE_FROZEN` -> `ACTIVE`)

1. **Confirm Human Approval**
   - For `FROZEN` nodes: obtain a clear engineering reason before unlocking.
   - For `IMMUTABLE_FROZEN` nodes (e.g., `control_plane_core`): **STOP** and obtain explicit human authorization first.

2. **Execute Audited Unfreeze**
   - Standard frozen node:
     ```bash
     python tools/arch_cli.py unfreeze <node_id> --reason "<clear audit reason>"
     ```
   - Immutable node (only with explicit human approval):
     ```bash
     python tools/arch_cli.py unfreeze <node_id> --reason "<clear audit reason>" --human-override
     ```

3. **Validate Graph & Audit Log**
   Run `python tools/arch_cli.py validate` and inspect the latest entry in `arch/freeze-log.jsonl`.
