import ELK from "elkjs/lib/elk.bundled.js";
import type { Edge, Node } from "@xyflow/react";
import { MarkerType } from "@xyflow/react";
import type {
  ArchGraph,
  ArchNode,
  BlastRole,
  DependencyEdgeType,
  TrustZone,
} from "../types/graph";
import { TRUST_ZONE_META } from "../types/graph";

const elk = new ELK();

const NODE_WIDTH = 250;
const NODE_HEIGHT = 104;
const MENTOR_NODE_HEIGHT = 88;

export interface ArchNodeFlowData extends Record<string, unknown> {
  archNode: ArchNode;
  mentorMode: boolean;
  viewMode: "mindmap" | "dag";
  blastRole: BlastRole;
}

export interface TrustZoneGroupData extends Record<string, unknown> {
  trustZone: TrustZone;
  label: string;
  border: string;
  bg: string;
  badgeText: string;
  nodeCount: number;
}

export const DEPENDENCY_EDGE_STYLE: Record<
  DependencyEdgeType,
  { color: string; strokeDasharray?: string; label: string }
> = {
  produces: { color: "#059669", label: "produces" },
  consumes: { color: "#2563eb", label: "consumes" },
  depends_on: { color: "#475569", label: "depends_on" },
  verifies: { color: "#d97706", strokeDasharray: "5 4", label: "verifies" },
  enforces: { color: "#dc2626", strokeDasharray: "3 3", label: "enforces" },
  blocks: { color: "#9333ea", strokeDasharray: "6 3", label: "blocks" },
};

/**
 * Tab 1 — Mindmap 2D horizontal tree layout using ONLY `decomposes_into` tree_edges.
 */
export async function buildMindmapLayout(
  graph: ArchGraph,
  mentorMode: boolean,
  selectedId: string | null
): Promise<{ nodes: Node[]; edges: Edge[] }> {
  const height = mentorMode ? MENTOR_NODE_HEIGHT : NODE_HEIGHT;
  const sortedNodes = [...graph.nodes].sort((a, b) => a.id.localeCompare(b.id));
  const sortedTreeEdges = [...graph.tree_edges].sort((a, b) =>
    `${a.from}->${a.to}`.localeCompare(`${b.from}->${b.to}`)
  );

  const elkGraph = {
    id: "mindmap-root",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.edgeRouting": "SPLINES",
      "elk.spacing.nodeNode": "28",
      "elk.layered.spacing.nodeNodeBetweenLayers": "72",
      "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
    },
    children: sortedNodes.map((n) => ({
      id: n.id,
      width: NODE_WIDTH,
      height,
    })),
    edges: sortedTreeEdges.map((e, idx) => ({
      id: `tree-${idx}-${e.from}-${e.to}`,
      sources: [e.from],
      targets: [e.to],
    })),
  };

  const laidOut = await elk.layout(elkGraph);
  const posMap = new Map<string, { x: number; y: number }>();
  for (const child of laidOut.children ?? []) {
    posMap.set(child.id, { x: child.x ?? 0, y: child.y ?? 0 });
  }

  const flowNodes: Node<ArchNodeFlowData>[] = sortedNodes.map((archNode) => {
    const pos = posMap.get(archNode.id) ?? { x: 0, y: 0 };
    return {
      id: archNode.id,
      type: "archNode",
      position: pos,
      data: {
        archNode,
        mentorMode,
        viewMode: "mindmap",
        blastRole: selectedId === archNode.id ? "selected" : "none",
      },
      selected: selectedId === archNode.id,
    };
  });

  const flowEdges: Edge[] = sortedTreeEdges.map((edge, idx) => ({
    id: `tree-${idx}-${edge.from}-${edge.to}`,
    source: edge.from,
    target: edge.to,
    type: "smoothstep",
    animated: false,
    style: { stroke: "#94a3b8", strokeWidth: 1.75 },
    markerEnd: { type: MarkerType.ArrowClosed, color: "#94a3b8", width: 16, height: 16 },
  }));

  return { nodes: flowNodes, edges: flowEdges };
}

/**
 * Tab 2 — 2D Layered DAG grouped visually by `trust_zone` (dashed security zone boxes)
 * displaying `produces`, `consumes`, `depends_on`, `verifies`, `enforces`, `blocks`.
 */
export async function buildDependencyDagLayout(
  graph: ArchGraph,
  mentorMode: boolean,
  selectedId: string | null,
  blastRoles: Record<string, BlastRole> | null,
  highlightedEdgeIds: Set<string> | null
): Promise<{ nodes: Node[]; edges: Edge[] }> {
  // Exclude structural Mindmap-only cluster containers from the Dependency DAG
  const dagNodes = graph.nodes
    .filter((n) => n.type !== "cluster")
    .sort((a, b) => a.id.localeCompare(b.id));
  const dagNodeIdSet = new Set(dagNodes.map((n) => n.id));
  const height = mentorMode ? MENTOR_NODE_HEIGHT : NODE_HEIGHT;

  const zoneOrder: TrustZone[] = [
    "EMLP_CLIENT",
    "EMLP_BACKEND_VERIFIER",
    "LLM_BOUNDARY_ZERO_PII",
    "SUPERSET_BI_ZONE",
    "READONLY_DB_ZONE",
    "DEV_CONTROL_PLANE",
  ];

  const byZone = new Map<TrustZone, ArchNode[]>();
  for (const node of dagNodes) {
    const list = byZone.get(node.trust_zone) ?? [];
    list.push(node);
    byZone.set(node.trust_zone, list);
  }

  const activeZones = zoneOrder.filter((z) => (byZone.get(z)?.length ?? 0) > 0);
  const validEdges = graph.dependency_edges
    .map((edge, idx) => ({
      edge,
      id: `dep-${idx}-${edge.from}-${edge.type}-${edge.to}`,
    }))
    .filter(({ edge }) => dagNodeIdSet.has(edge.from) && dagNodeIdSet.has(edge.to));

  const elkGraph = {
    id: "dag-root",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.hierarchyHandling": "INCLUDE_CHILDREN",
      "elk.spacing.nodeNode": "30",
      "elk.layered.spacing.nodeNodeBetweenLayers": "68",
      "elk.padding": "[top=44,left=20,bottom=20,right=20]",
    },
    children: activeZones.map((zone) => {
      const members = byZone.get(zone) ?? [];
      return {
        id: `zone__${zone}`,
        layoutOptions: {
          "elk.algorithm": "layered",
          "elk.direction": "RIGHT",
          "elk.padding": "[top=44,left=20,bottom=20,right=20]",
          "elk.spacing.nodeNode": "26",
          "elk.layered.spacing.nodeNodeBetweenLayers": "54",
        },
        children: members.map((m) => ({
          id: m.id,
          width: NODE_WIDTH,
          height,
        })),
      };
    }),
    edges: validEdges.map(({ id, edge }) => ({
      id,
      sources: [edge.from],
      targets: [edge.to],
    })),
  };

  const laidOut = await elk.layout(elkGraph);
  const flowNodes: Node[] = [];

  for (const zoneChild of laidOut.children ?? []) {
    const zoneKey = zoneChild.id.replace("zone__", "") as TrustZone;
    const meta = TRUST_ZONE_META[zoneKey];
    const members = zoneChild.children ?? [];

    flowNodes.push({
      id: zoneChild.id,
      type: "trustZoneGroup",
      position: { x: zoneChild.x ?? 0, y: zoneChild.y ?? 0 },
      style: {
        width: zoneChild.width ?? 320,
        height: zoneChild.height ?? 180,
      },
      selectable: false,
      draggable: false,
      data: {
        trustZone: zoneKey,
        label: meta.label,
        border: meta.border,
        bg: meta.bg,
        badgeText: meta.badgeText,
        nodeCount: members.length,
      } satisfies TrustZoneGroupData,
    });

    for (const leaf of members) {
      const archNode = dagNodes.find((n) => n.id === leaf.id);
      if (!archNode) continue;
      const role: BlastRole = blastRoles
        ? (blastRoles[archNode.id] ?? "dimmed")
        : selectedId === archNode.id
          ? "selected"
          : "none";

      flowNodes.push({
        id: archNode.id,
        type: "archNode",
        parentId: zoneChild.id,
        extent: "parent",
        position: { x: leaf.x ?? 20, y: leaf.y ?? 44 },
        data: {
          archNode,
          mentorMode,
          viewMode: "dag",
          blastRole: role,
        } satisfies ArchNodeFlowData,
        selected: selectedId === archNode.id,
      });
    }
  }

  const flowEdges: Edge[] = validEdges.map(({ id, edge }) => {
    const spec = DEPENDENCY_EDGE_STYLE[edge.type];
    const isHighlighted = highlightedEdgeIds ? highlightedEdgeIds.has(id) : true;
    return {
      id,
      source: edge.from,
      target: edge.to,
      type: "smoothstep",
      label: spec.label,
      animated: Boolean(highlightedEdgeIds && isHighlighted && edge.type !== "enforces"),
      style: {
        stroke: spec.color,
        strokeWidth: isHighlighted ? 2.2 : 1.2,
        strokeDasharray: spec.strokeDasharray,
        opacity: isHighlighted ? 0.95 : 0.16,
      },
      labelStyle: {
        fill: spec.color,
        fontSize: 10,
        fontWeight: 600,
        opacity: isHighlighted ? 1 : 0.15,
      },
      labelBgStyle: {
        fill: "#ffffff",
        fillOpacity: isHighlighted ? 0.9 : 0.2,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: spec.color,
        width: 15,
        height: 15,
      },
    };
  });

  return { nodes: flowNodes, edges: flowEdges };
}
