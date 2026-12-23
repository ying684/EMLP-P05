---
name: slice-and-code
description: >-
  Execute bounded implementation on a single ACTIVE node using arch slice (--role coder),
  targeted Blast Radius pytest verification, and arch guard/verify gates with at most 2 fix rounds.
---

# Slice and Code (Single ACTIVE Node Workflow)

Use this skill whenever implementing or modifying code for an `ACTIVE` module node in `arch/graph.yaml`.

## Prerequisites
- Confirm the target `<node_id>` is in state `ACTIVE` in `arch/graph.yaml` and matches your assigned owner (`nhan` or `chau`).
- Do **not** read unrelated repository modules or frozen implementation code.

## 5-Step Procedure

1. **Generate Bounded Context Pack**
   Run:
   ```bash
   python tools/arch_cli.py slice <node_id> --role coder --out .agent/context_pack.md
   ```
   Read `.agent/context_pack.md` completely. Respect `FORBIDDEN_PATHS`, `FROZEN_INTERFACES`, and `MANDATORY_SECURITY_GATES`.

2. **Edit Strictly Within `EDITABLE_FILES`**
   Modify **only** the 2–4 files listed under `EDITABLE_FILES` for `<node_id>`.
   - Implement exact function signatures required by `MANDATORY_SECURITY_GATES`.
   - Conform strictly to adjacent contract schemas in `FROZEN_INTERFACES`.
   - Never add unpinned dependencies or undeclared cross-module imports.

3. **Run Targeted Blast Radius Tests**
   Execute `pytest` on every test file listed under `REQUIRED_TESTS`:
   ```bash
   pytest <required_test_paths>
   ```

4. **Run Governance & Security Exit Gates**
   Execute both control-plane gates and confirm exit code `0`:
   ```bash
   python tools/arch_cli.py guard
   python tools/arch_cli.py verify
   ```

5. **Bounded Fix Loop (Max 2 Rounds)**
   - If step 3 or step 4 fails, diagnose from the exact error output and apply a targeted fix within `EDITABLE_FILES`, then re-run steps 3 and 4.
   - **Hard stop after 2 failed fix iterations:** Do not loop endlessly or widen scope outside `EDITABLE_FILES`. Report the exact failure, command output, and blocker to the user.
