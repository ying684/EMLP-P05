import type { ArchGraph, ArchNode, BlastRole } from "../types/graph";

export interface BlastRadiusResult {
  selectedId: string;
  roles: Record<string, BlastRole>;
  frozenNeighbors: ArchNode[];
  affectedDownstream: ArchNode[];
  affectedTests: ArchNode[];
  highlightedEdgeIds: Set<string>;
}

const LOCKED_STATES = new Set(["FROZEN", "IMMUTABLE_FROZEN"]);

/**
 * Deterministic 1-2 hop BFS Blast-Radius Simulator across dependency_edges.
 * - Selected node -> blue ("selected")
 * - Frozen / Immutable-Frozen neighbors within 1-2 hops (or locked nodes) -> gray + lock ("frozen_boundary")
 * - Affected downstream nodes (produces / reverse consumes / reverse depends_on)
 *   and linked test_case nodes (verifies) within 1-2 hops -> warning orange ("affected")
 */
export function computeBlastRadius(
  graph: ArchGraph,
  selectedId: string,
  maxHops = 2
): BlastRadiusResult {
  const nodeMap = new Map<string, ArchNode>();
  for (const node of graph.nodes) {
    nodeMap.set(node.id, node);
  }

  const undirected = new Map<string, Set<string>>();
  const downstream = new Map<string, Set<string>>();

  const addEdge = (map: Map<string, Set<string>>, a: string, b: string) => {
    let set = map.get(a);
    if (!set) {
      set = new Set<string>();
      map.set(a, set);
    }
    set.add(b);
  };

  for (const edge of graph.dependency_edges) {
    addEdge(undirected, edge.from, edge.to);
    addEdge(undirected, edge.to, edge.from);

    if (edge.type === "produces") {
      addEdge(downstream, edge.from, edge.to);
    } else if (edge.type === "consumes" || edge.type === "depends_on") {
      addEdge(downstream, edge.to, edge.from);
    }
  }

  const bfs = (adj: Map<string, Set<string>>): Set<string> => {
    const visited = new Set<string>([selectedId]);
    const queue: Array<[string, number]> = [[selectedId, 0]];
    while (queue.length > 0) {
      const current = queue.shift();
      if (!current) break;
      const [currId, depth] = current;
      if (depth >= maxHops) continue;
      const neighbors = Array.from(adj.get(currId) ?? []).sort();
      for (const nextId of neighbors) {
        if (!visited.has(nextId)) {
          visited.add(nextId);
          queue.push([nextId, depth + 1]);
        }
      }
    }
    return visited;
  };

  const neighborhoodIds = bfs(undirected);
  const downstreamIds = bfs(downstream);
  downstreamIds.delete(selectedId);

  // Tests directly verifying selected node or any affected 1-2 hop node
  const affectedTestIds = new Set<string>();
  const impactedCore = new Set<string>([selectedId, ...downstreamIds]);
  for (const edge of graph.dependency_edges) {
    if (edge.type === "verifies" && impactedCore.has(edge.to)) {
      const testNode = nodeMap.get(edge.from);
      if (testNode?.type === "test_case") {
        affectedTestIds.add(testNode.id);
      }
    }
  }
  for (const nid of neighborhoodIds) {
    if (nid !== selectedId && nodeMap.get(nid)?.type === "test_case") {
      affectedTestIds.add(nid);
    }
  }

  const roles: Record<string, BlastRole> = {};
  const frozenNeighbors: ArchNode[] = [];
  const affectedDownstream: ArchNode[] = [];
  const affectedTests: ArchNode[] = [];

  for (const node of graph.nodes) {
    if (node.id === selectedId) {
      roles[node.id] = "selected";
      continue;
    }

    const isLocked = LOCKED_STATES.has(node.state);
    if (isLocked && (neighborhoodIds.has(node.id) || node.state === "IMMUTABLE_FROZEN")) {
      roles[node.id] = "frozen_boundary";
      frozenNeighbors.push(node);
      continue;
    }

    if (affectedTestIds.has(node.id)) {
      roles[node.id] = "affected";
      affectedTests.push(node);
      continue;
    }

    if (downstreamIds.has(node.id)) {
      roles[node.id] = "affected";
      affectedDownstream.push(node);
      continue;
    }

    roles[node.id] = "dimmed";
  }

  const activeSet = new Set<string>([
    selectedId,
    ...frozenNeighbors.map((n) => n.id),
    ...affectedDownstream.map((n) => n.id),
    ...affectedTests.map((n) => n.id),
  ]);

  const highlightedEdgeIds = new Set<string>();
  graph.dependency_edges.forEach((edge, idx) => {
    if (activeSet.has(edge.from) && activeSet.has(edge.to)) {
      highlightedEdgeIds.add(`dep-${idx}-${edge.from}-${edge.type}-${edge.to}`);
    }
  });

  frozenNeighbors.sort((a, b) => a.id.localeCompare(b.id));
  affectedDownstream.sort((a, b) => a.id.localeCompare(b.id));
  affectedTests.sort((a, b) => a.id.localeCompare(b.id));

  return {
    selectedId,
    roles,
    frozenNeighbors,
    affectedDownstream,
    affectedTests,
    highlightedEdgeIds,
  };
}
