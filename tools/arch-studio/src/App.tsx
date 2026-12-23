import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Eye,
  GitBranch,
  KeyRound,
  Lock,
  Network,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { ApiError, StudioApiClient, sanitizeLoopbackApiBase } from "./api/client";
import { AddNodeModal } from "./components/AddNodeModal";
import { ArchNodeCard } from "./components/ArchNodeCard";
import { ContractDrawer } from "./components/ContractDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { TrustZoneGroupNode } from "./components/TrustZoneGroupNode";
import type {
  ArchGraph,
  ArchNode,
  ExampleResponse,
  SliceResponse,
} from "./types/graph";
import { computeBlastRadius } from "./utils/blastRadius";
import {
  buildDependencyDagLayout,
  buildMindmapLayout,
  DEPENDENCY_EDGE_STYLE,
} from "./utils/elkLayout";

const NODE_TYPES = {
  archNode: ArchNodeCard,
  trustZoneGroup: TrustZoneGroupNode,
};

const STORAGE_TOKEN_KEY = "emlp_p05_studio_token";
const STORAGE_API_KEY = "emlp_p05_studio_api";

function bootstrapCredentials(): { token: string; apiBase: string } {
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const queryParams = new URLSearchParams(window.location.search);

  const urlToken = hashParams.get("token") ?? queryParams.get("token");
  const urlApi = hashParams.get("api") ?? queryParams.get("api");

  if (urlToken || urlApi) {
    if (urlToken) {
      window.sessionStorage.setItem(STORAGE_TOKEN_KEY, urlToken.trim());
    }
    if (urlApi) {
      window.sessionStorage.setItem(
        STORAGE_API_KEY,
        sanitizeLoopbackApiBase(urlApi)
      );
    }
    window.history.replaceState(null, "", window.location.pathname);
  }

  return {
    token: window.sessionStorage.getItem(STORAGE_TOKEN_KEY) ?? "",
    apiBase: sanitizeLoopbackApiBase(
      window.sessionStorage.getItem(STORAGE_API_KEY)
    ),
  };
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return true;
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  const ok = document.execCommand("copy");
  document.body.removeChild(ta);
  return ok;
}

function StudioAppInner() {
  const initial = useMemo(() => bootstrapCredentials(), []);
  const [token, setToken] = useState(initial.token);
  const [apiBase, setApiBase] = useState(initial.apiBase);
  const [tokenDraft, setTokenDraft] = useState(initial.token);
  const [apiDraft, setApiDraft] = useState(initial.apiBase);
  const [authError, setAuthError] = useState<string | null>(null);

  const [graph, setGraph] = useState<ArchGraph | null>(null);
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<"mindmap" | "dag">("mindmap");
  const [mentorMode, setMentorMode] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const [flowNodes, setFlowNodes] = useState<Node[]>([]);
  const [flowEdges, setFlowEdges] = useState<Edge[]>([]);

  // Contract slide-over drawer state
  const [drawerNode, setDrawerNode] = useState<ArchNode | null>(null);
  const [exampleData, setExampleData] = useState<ExampleResponse | null>(null);
  const [exampleLoading, setExampleLoading] = useState(false);
  const [exampleError, setExampleError] = useState<string | null>(null);

  // Add feedback/feature modal state
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [savingGraph, setSavingGraph] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Context slicer state
  const [sliceResult, setSliceResult] = useState<SliceResponse | null>(null);
  const [sliceLoading, setSliceLoading] = useState(false);
  const [sliceError, setSliceError] = useState<string | null>(null);

  const client = useMemo(
    () => (token ? new StudioApiClient(apiBase, token) : null),
    [apiBase, token]
  );

  const loadGraph = useCallback(async () => {
    if (!client) return;
    setLoadingGraph(true);
    setGraphError(null);
    setAuthError(null);
    try {
      const data = await client.getGraph();
      setGraph(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthError(
          "Token phiên không hợp lệ hoặc đã hết hạn. Vui lòng dán Bearer Token mới từ terminal arch_studio_api.py."
        );
        setToken("");
        window.sessionStorage.removeItem(STORAGE_TOKEN_KEY);
      } else {
        setGraphError(err instanceof Error ? err.message : "Không thể tải arch/graph.yaml");
      }
    } finally {
      setLoadingGraph(false);
    }
  }, [client]);

  useEffect(() => {
    if (client) {
      void loadGraph();
    }
  }, [client, loadGraph]);

  const selectedNode = useMemo(
    () => graph?.nodes.find((n) => n.id === selectedNodeId) ?? null,
    [graph, selectedNodeId]
  );

  const blastRadius = useMemo(() => {
    if (!graph || !selectedNodeId || activeTab !== "dag") return null;
    return computeBlastRadius(graph, selectedNodeId, 2);
  }, [graph, selectedNodeId, activeTab]);

  // Recompute 2D ELK layout whenever graph, tab, mentorMode, or blastRadius changes
  useEffect(() => {
    if (!graph) {
      setFlowNodes([]);
      setFlowEdges([]);
      return;
    }

    let cancelled = false;
    const runLayout = async () => {
      const laid =
        activeTab === "mindmap"
          ? await buildMindmapLayout(graph, mentorMode, selectedNodeId)
          : await buildDependencyDagLayout(
              graph,
              mentorMode,
              selectedNodeId,
              blastRadius?.roles ?? null,
              blastRadius?.highlightedEdgeIds ?? null
            );
      if (!cancelled) {
        setFlowNodes(laid.nodes);
        setFlowEdges(laid.edges);
      }
    };
    void runLayout();
    return () => {
      cancelled = true;
    };
  }, [graph, activeTab, mentorMode, selectedNodeId, blastRadius]);

  const openContractExample = useCallback(
    async (node: ArchNode) => {
      if (!client || !node.example_file) return;
      setDrawerNode(node);
      setExampleLoading(true);
      setExampleError(null);
      setExampleData(null);
      try {
        const res = await client.getExample(node.example_file);
        setExampleData(res);
      } catch (err) {
        setExampleError(
          err instanceof Error ? err.message : "Không thể đọc tệp ví dụ JSON."
        );
      } finally {
        setExampleLoading(false);
      }
    },
    [client]
  );

  const handleNodeClick: NodeMouseHandler = useCallback(
    (_event, node) => {
      if (node.type === "trustZoneGroup") return;
      setSelectedNodeId(node.id);
      setSliceError(null);

      const archNode = graph?.nodes.find((n) => n.id === node.id);
      if (archNode && mentorMode && archNode.type === "contract" && archNode.example_file) {
        void openContractExample(archNode);
      }
    },
    [graph, mentorMode, openContractExample]
  );

  const handleConnectSubmit = (event: FormEvent) => {
    event.preventDefault();
    const cleanToken = tokenDraft.trim();
    const cleanApi = sanitizeLoopbackApiBase(apiDraft.trim());
    if (!cleanToken) {
      setAuthError("Vui lòng nhập Session Bearer Token.");
      return;
    }
    window.sessionStorage.setItem(STORAGE_TOKEN_KEY, cleanToken);
    window.sessionStorage.setItem(STORAGE_API_KEY, cleanApi);
    setApiBase(cleanApi);
    setToken(cleanToken);
  };

  const handleAddNodeSubmit = async (
    newNode: ArchNode,
    parentId: string,
    blocksTargetId: string | null
  ) => {
    if (!client || !graph) return;
    setSavingGraph(true);
    setSaveError(null);
    try {
      const nextGraph: ArchGraph = {
        ...graph,
        nodes: [...graph.nodes, newNode],
        tree_edges: [
          ...graph.tree_edges,
          { from: parentId, to: newNode.id, type: "decomposes_into" },
        ],
        dependency_edges: blocksTargetId
          ? [
              ...graph.dependency_edges,
              {
                from: newNode.id,
                to: blocksTargetId,
                type: "blocks",
                note: "Added via Arch Studio Mentor Mode",
              },
            ]
          : [...graph.dependency_edges],
      };

      const saved = await client.putGraph(nextGraph);
      setGraph(saved);
      setSelectedNodeId(newNode.id);
      setAddModalOpen(false);
      setStatusMessage(`Đã lưu '${newNode.id}' vào arch/graph.yaml (arch validate PASS).`);
      window.setTimeout(() => setStatusMessage(null), 4000);
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : "Không thể lưu thay đổi vào arch/graph.yaml."
      );
    } finally {
      setSavingGraph(false);
    }
  };

  const handleCopySlice = async (
    nodeId: string,
    role: "coder" | "reviewer"
  ): Promise<boolean> => {
    if (!client) return false;
    setSliceLoading(true);
    setSliceError(null);
    try {
      const res = await client.sliceNode(nodeId, role);
      setSliceResult(res);
      await copyTextToClipboard(res.content);
      setStatusMessage(
        `Đã sao chép gói ngữ cảnh ${nodeId} (${role}, ~${res.est_tokens} tokens).`
      );
      window.setTimeout(() => setStatusMessage(null), 3500);
      return true;
    } catch (err) {
      setSliceError(err instanceof Error ? err.message : "arch slice thất bại.");
      return false;
    } finally {
      setSliceLoading(false);
    }
  };

  if (!token) {
    return (
      <main className="token-gate-page">
        <div className="token-gate-card">
          <div className="gate-badge">
            <Lock size={16} />
            <span>Hardened Loopback Studio (127.0.0.1)</span>
          </div>
          <h1>EMLP-P05 Arch Studio 2D</h1>
          <p>
            Dán <strong>Session Bearer Token</strong> in ra từ terminal khi khởi động{" "}
            <code>python tools/arch_studio_api.py</code> hoặc mở trực tiếp URL có sẵn{" "}
            <code>#token=...</code>.
          </p>

          {authError && (
            <div className="error-box" role="alert">
              {authError}
            </div>
          )}

          <form onSubmit={handleConnectSubmit} className="gate-form">
            <div className="form-field">
              <label htmlFor="api-base-input">Local API URL (chỉ chấp nhận loopback)</label>
              <input
                id="api-base-input"
                type="url"
                value={apiDraft}
                onChange={(e) => setApiDraft(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="session-token-input">Session Bearer Token</label>
              <input
                id="session-token-input"
                type="password"
                value={tokenDraft}
                onChange={(e) => setTokenDraft(e.target.value)}
                placeholder="Dán token 256-bit từ terminal..."
                autoComplete="off"
                required
              />
            </div>

            <button type="submit" className="btn-primary full-width">
              <KeyRound size={15} />
              <span>Kết nối Studio API</span>
            </button>
          </form>
        </div>
      </main>
    );
  }

  return (
    <div className="studio-shell">
      <header className="studio-topbar">
        <div className="brand-block">
          <span className="brand-pill">EMLP-P05</span>
          <h1>Arch Studio 2D</h1>
          {graph && (
            <span className="graph-stats">
              {graph.nodes.length} nodes · {graph.tree_edges.length} tree ·{" "}
              {graph.dependency_edges.length} deps
            </span>
          )}
        </div>

        <nav className="tab-switcher" role="tablist" aria-label="Góc chiếu 2D">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "mindmap"}
            className={`tab-btn ${activeTab === "mindmap" ? "active" : ""}`}
            onClick={() => setActiveTab("mindmap")}
          >
            <GitBranch size={15} />
            <span>Tab 1 · Mindmap 2D</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "dag"}
            className={`tab-btn ${activeTab === "dag" ? "active" : ""}`}
            onClick={() => setActiveTab("dag")}
          >
            <Network size={15} />
            <span>Tab 2 · Dependency &amp; Blast-Radius</span>
          </button>
        </nav>

        <div className="toolbar-actions">
          <button
            type="button"
            className={`btn-toggle ${mentorMode ? "active" : ""}`}
            aria-pressed={mentorMode}
            onClick={() => setMentorMode((prev) => !prev)}
          >
            {mentorMode ? <ShieldCheck size={15} /> : <Eye size={15} />}
            <span>Mentor Mode: {mentorMode ? "ON" : "OFF"}</span>
          </button>

          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setSaveError(null);
              setAddModalOpen(true);
            }}
            disabled={!graph}
          >
            <Plus size={15} />
            <span>+ Thêm ghi chú / tính năng</span>
          </button>

          <button
            type="button"
            className="btn-secondary"
            onClick={() => void loadGraph()}
            disabled={loadingGraph}
            title="Tải lại arch/graph.yaml"
          >
            <RefreshCw size={14} className={loadingGraph ? "spin" : ""} />
            <span>Sync</span>
          </button>
        </div>
      </header>

      {statusMessage && (
        <div className="status-banner" role="status" aria-live="polite">
          {statusMessage}
        </div>
      )}

      {graphError && (
        <div className="error-banner" role="alert">
          <span>{graphError}</span>
          <button type="button" className="btn-secondary btn-sm" onClick={() => void loadGraph()}>
            Thử lại
          </button>
        </div>
      )}

      <div className="studio-main">
        <section className="canvas-pane" aria-label="Đồ thị kiến trúc 2D">
          <div className="legend-bar">
            {activeTab === "mindmap" ? (
              <>
                <span className="legend-item">
                  <span className="dot owner-nhan" /> Nhân
                </span>
                <span className="legend-item">
                  <span className="dot owner-chau" /> Châu
                </span>
                <span className="legend-item">
                  <Lock size={12} /> FROZEN / IMMUTABLE
                </span>
                {mentorMode && (
                  <span className="legend-item mentor-highlight">
                    <ShieldCheck size={13} /> Mentor Mode: ẩn code_paths/sha256 · bấm
                    Contract xem JSON mẫu
                  </span>
                )}
              </>
            ) : (
              <>
                <span className="legend-item">
                  <span className="dot dot-selected" /> Node đang chọn
                </span>
                <span className="legend-item">
                  <span className="dot dot-frozen" /> FROZEN cấm chạm
                </span>
                <span className="legend-item">
                  <span className="dot dot-affected" /> Downstream / Test bị ảnh hưởng
                </span>
                <span className="legend-sep">|</span>
                {Object.entries(DEPENDENCY_EDGE_STYLE).map(([k, v]) => (
                  <span key={k} className="legend-edge" style={{ color: v.color }}>
                    — {v.label}
                  </span>
                ))}
              </>
            )}
          </div>

          <div className="flow-container">
            {loadingGraph && !graph ? (
              <div className="canvas-state">Đang tải arch/graph.yaml...</div>
            ) : (
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                nodeTypes={NODE_TYPES}
                onNodeClick={handleNodeClick}
                onPaneClick={() => setSelectedNodeId(null)}
                fitView
                fitViewOptions={{ padding: 0.16 }}
                minZoom={0.2}
                maxZoom={1.8}
                proOptions={{ hideAttribution: true }}
              >
                <Background gap={20} size={1} color="#cbd5e1" />
                <Controls showInteractive={false} />
                <MiniMap
                  pannable
                  zoomable
                  nodeStrokeWidth={2}
                  style={{ height: 110, width: 170 }}
                />
              </ReactFlow>
            )}
          </div>
        </section>

        <InspectorPanel
          selectedNode={selectedNode}
          blastRadius={blastRadius}
          mentorMode={mentorMode}
          viewMode={activeTab}
          sliceResult={sliceResult}
          sliceLoading={sliceLoading}
          sliceError={sliceError}
          onOpenContract={(n) => void openContractExample(n)}
          onCopySlice={handleCopySlice}
        />
      </div>

      <ContractDrawer
        contractNode={drawerNode}
        example={exampleData}
        loading={exampleLoading}
        error={exampleError}
        mentorMode={mentorMode}
        onClose={() => setDrawerNode(null)}
        onRetry={() => {
          if (drawerNode) void openContractExample(drawerNode);
        }}
      />

      {graph && (
        <AddNodeModal
          open={addModalOpen}
          graph={graph}
          defaultParentId={selectedNodeId ?? "cluster_governance_control"}
          saving={savingGraph}
          serverError={saveError}
          onClose={() => setAddModalOpen(false)}
          onSubmit={handleAddNodeSubmit}
        />
      )}
    </div>
  );
}

export function App() {
  return (
    <ReactFlowProvider>
      <StudioAppInner />
    </ReactFlowProvider>
  );
}

export default App;
