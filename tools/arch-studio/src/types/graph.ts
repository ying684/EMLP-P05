export type NodeType =
  | "output_root"
  | "cluster"
  | "module"
  | "contract"
  | "security_gate"
  | "test_case"
  | "feedback_item";

export type Owner = "nhan" | "chau" | "shared";

export type NodeState =
  | "DRAFT"
  | "ACTIVE"
  | "FROZEN"
  | "IMMUTABLE_FROZEN"
  | "DEPRECATED";

export type TrustZone =
  | "EMLP_CLIENT"
  | "EMLP_BACKEND_VERIFIER"
  | "LLM_BOUNDARY_ZERO_PII"
  | "SUPERSET_BI_ZONE"
  | "READONLY_DB_ZONE"
  | "DEV_CONTROL_PLANE";

export type DataClassification =
  | "PUBLIC"
  | "METADATA_ONLY"
  | "RESTRICTED_PII"
  | "CREDENTIALS";

export type DependencyEdgeType =
  | "produces"
  | "consumes"
  | "depends_on"
  | "verifies"
  | "enforces"
  | "blocks";

export interface ChecklistItem {
  id: string;
  item: string;
  status: "OPEN" | "IN_PROGRESS" | "DONE";
}

export interface ArchNode {
  id: string;
  type: NodeType;
  title: string;
  summary: string;
  owner: Owner;
  state: NodeState;
  trust_zone: TrustZone;
  data_classification: DataClassification;
  code_paths: string[];
  security_invariants: string[];
  schema_file?: string;
  schema_sha256?: string;
  example_file?: string;
  gate_signatures?: string[];
  test_ids?: string[];
  checklist?: ChecklistItem[];
}

export interface TreeEdge {
  from: string;
  to: string;
  type: "decomposes_into";
}

export interface DependencyEdge {
  from: string;
  to: string;
  type: DependencyEdgeType;
  note?: string;
}

export interface ArchGraph {
  schema_version: string;
  project: string;
  nodes: ArchNode[];
  tree_edges: TreeEdge[];
  dependency_edges: DependencyEdge[];
}

export interface ExampleResponse {
  path: string;
  filename: string;
  content: unknown;
}

export interface SliceResponse {
  node_id: string;
  role: "coder" | "reviewer";
  chars: number;
  est_tokens: number;
  content: string;
}

export type BlastRole = "none" | "selected" | "frozen_boundary" | "affected" | "dimmed";

export const TRUST_ZONE_META: Record<
  TrustZone,
  { label: string; border: string; bg: string; badgeText: string }
> = {
  EMLP_CLIENT: {
    label: "EMLP_CLIENT (Browser Wizard)",
    border: "#0284c7",
    bg: "rgba(224, 242, 254, 0.45)",
    badgeText: "#0369a1",
  },
  EMLP_BACKEND_VERIFIER: {
    label: "EMLP_BACKEND_VERIFIER (Local PII Strip)",
    border: "#059669",
    bg: "rgba(209, 250, 229, 0.45)",
    badgeText: "#047857",
  },
  LLM_BOUNDARY_ZERO_PII: {
    label: "LLM_BOUNDARY_ZERO_PII (Zero-PII & Guardrails)",
    border: "#d97706",
    bg: "rgba(254, 243, 199, 0.45)",
    badgeText: "#b45309",
  },
  SUPERSET_BI_ZONE: {
    label: "SUPERSET_BI_ZONE (Compiler, RLS & Embed)",
    border: "#7c3aed",
    bg: "rgba(237, 233, 254, 0.45)",
    badgeText: "#6d28d9",
  },
  READONLY_DB_ZONE: {
    label: "READONLY_DB_ZONE (Read-Only SQL)",
    border: "#0f766e",
    bg: "rgba(204, 251, 241, 0.45)",
    badgeText: "#115e59",
  },
  DEV_CONTROL_PLANE: {
    label: "DEV_CONTROL_PLANE (Governance & CI)",
    border: "#475569",
    bg: "rgba(226, 232, 240, 0.55)",
    badgeText: "#334155",
  },
};
