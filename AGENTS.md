# EMLP-P05 Control Plane Invariants

Always-on governance rules for the EMLP-P05 Embedded Auto Dashboard repository (3 layers: Feature Store, Model Prod, Business KPIs).

## 1. SSOT & Scope Discipline
- `arch/graph.yaml` is the Single Source of Truth (SSOT) for ownership, trust zones, contracts, tests, and lock states.
- **ACTIVE-Only Edits:** Only modify files listed in `code_paths` of a single node whose `state` is `ACTIVE`.
- **Context Slicing First:** Never scan or bulk-read the entire repository. Generate a bounded context pack first:
  `python tools/arch_cli.py slice <node_id> --role coder --out .agent/context_pack.md`
- **No Legacy Workflows:** Never create `.agents/workflows/`. All multi-step procedures live in `.agents/skills/<skill-name>/SKILL.md`.

## 2. Frozen & Immutable Boundaries
- Never modify any path belonging to a `FROZEN` or `IMMUTABLE_FROZEN` node.
- `control_plane_core` (`IMMUTABLE_FROZEN`) locks `AGENTS.md`, `.agents/**`, `tools/arch_cli.py`, `.pre-commit-config.yaml`, and `.github/workflows/**`. Unlocking requires explicit human approval via `arch unfreeze control_plane_core --reason "<reason>" --human-override`.
- Cross-module communication uses JSON Schema contracts in `contracts/*.schema.json`; undeclared Python imports across module boundaries are forbidden.

## 3. Team Ownership Split
- **`nhan`:** `mod_profiler_pii`, `mod_output_intent`, `mod_guardrails_5gates`, `mod_wizard_draft_review` (Wizard Steps 1-3), `contract_data_profile`, `contract_dashboard_spec`.
- **`chau`:** `mod_superset_compiler`, `mod_superset_embed_rls`, `mod_webhook_drift` (Wizard Step 4), `contract_embedded_token`.

## 4. Security & Supply Chain Non-Negotiables
- **Zero-PII LLM Boundary:** Never send raw rows, PII, `sample_values`, string `min`/`max`, or secrets to any LLM or context pack.
- **Forbidden Files:** Never read or include `.env*`, `*.pem`, `*.key`, or `*secret*` files.
- **Dependency Pinning:** Never install unapproved or unpinned packages. All Python dependencies must be pinned in `pyproject.toml`.
- **No Gate Bypass:** Never run `git commit --no-verify`, never add `# gitleaks:allow`, and never insert `# nosec` or `# nosemgrep` suppressions in bulk.

## 5. Mandatory Exit Gate
Before finishing any coding task, run and verify exit code `0`:
1. Targeted `pytest` covering the node's 1-2 hop Blast Radius (`TC01`..`TC10`).
2. `python tools/arch_cli.py guard`
3. `python tools/arch_cli.py verify`
