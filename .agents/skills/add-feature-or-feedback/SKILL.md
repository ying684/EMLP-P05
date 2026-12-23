---
name: add-feature-or-feedback
description: >-
  Add a new module, contract, security gate, test cluster, or mentor feedback item to arch/graph.yaml
  with proper tree_edges, dependency_edges, trust_zone, owner, and validation.
---

# Add Feature or Mentor Feedback to SSOT Graph

Use this skill whenever onboarding a new component or logging structured mentor feedback into `arch/graph.yaml`.

## Procedure

1. **Classify the New Node**
   Choose the exact `type` from the 7 schema-allowed values:
   `output_root | cluster | module | contract | security_gate | test_case | feedback_item`.
   Assign mandatory metadata:
   - `id`: snake_case unique identifier (`^[a-z0-9_]+$`).
   - `owner`: `nhan`, `chau`, or `shared`.
   - `state`: start as `DRAFT` or `ACTIVE` (never skip validation).
   - `trust_zone`: one of `EMLP_CLIENT`, `EMLP_BACKEND_VERIFIER`, `LLM_BOUNDARY_ZERO_PII`, `SUPERSET_BI_ZONE`, `READONLY_DB_ZONE`, `DEV_CONTROL_PLANE`.
   - `data_classification`: `PUBLIC`, `METADATA_ONLY`, `RESTRICTED_PII`, or `CREDENTIALS`.
   - `code_paths[]` and `security_invariants[]`.
   - For `contract` nodes: also provide `schema_file`, `schema_sha256`, and `example_file`.
   - For `feedback_item` nodes: record structured `checklist` items (`id`, `item`, `status`).

2. **Attach Exactly 1 Tree Edge (`tree_edges`)**
   Add a single `{from: <parent_cluster_id>, to: <new_node_id>, type: decomposes_into}` entry under `tree_edges`.
   - Preserve the strict Mindmap 2D tree invariant: zero cycles, exactly 1 parent per non-root node.

3. **Declare Dependency Edges (`dependency_edges`)**
   Explicitly declare cross-node relationships using only allowed types:
   `produces | consumes | depends_on | verifies | enforces | blocks`.
   - Link every new `module` to at least 1 `test_case` via `verifies` and relevant `security_gate` via `enforces`.
   - Link blocking mentor feedback via `blocks`.

4. **Create Declared Stubs & Validate**
   Ensure every non-glob file in `code_paths` exists on disk, then run:
   ```bash
   python tools/arch_cli.py validate
   python tools/arch_cli.py verify
   ```
   Fix any schema, tree, orphan, or dependency violation before finishing.
