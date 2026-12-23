import { useEffect, useRef, useState, type FormEvent } from "react";
import { Plus, X } from "lucide-react";
import type {
  ArchGraph,
  ArchNode,
  DataClassification,
  NodeState,
  NodeType,
  Owner,
  TrustZone,
} from "../types/graph";

interface AddNodeModalProps {
  open: boolean;
  graph: ArchGraph;
  defaultParentId: string;
  saving: boolean;
  serverError: string | null;
  onClose: () => void;
  onSubmit: (newNode: ArchNode, parentId: string, blocksTargetId: string | null) => Promise<void>;
}

const TRUST_ZONES: TrustZone[] = [
  "DEV_CONTROL_PLANE",
  "EMLP_CLIENT",
  "EMLP_BACKEND_VERIFIER",
  "LLM_BOUNDARY_ZERO_PII",
  "SUPERSET_BI_ZONE",
  "READONLY_DB_ZONE",
];

const DATA_CLASSIFICATIONS: DataClassification[] = [
  "PUBLIC",
  "METADATA_ONLY",
  "RESTRICTED_PII",
  "CREDENTIALS",
];

const CREATABLE_TYPES: NodeType[] = [
  "feedback_item",
  "module",
  "security_gate",
  "test_case",
  "cluster",
];

export function AddNodeModal({
  open,
  graph,
  defaultParentId,
  saving,
  serverError,
  onClose,
  onSubmit,
}: AddNodeModalProps) {
  const idInputRef = useRef<HTMLInputElement | null>(null);
  const [nodeType, setNodeType] = useState<NodeType>("feedback_item");
  const [id, setId] = useState("");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [parentId, setParentId] = useState(defaultParentId);
  const [owner, setOwner] = useState<Owner>("shared");
  const [state, setState] = useState<NodeState>("DRAFT");
  const [trustZone, setTrustZone] = useState<TrustZone>("DEV_CONTROL_PLANE");
  const [classification, setClassification] = useState<DataClassification>("PUBLIC");
  const [invariant, setInvariant] = useState("");
  const [checklistText, setChecklistText] = useState("");
  const [blocksRoot, setBlocksRoot] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setParentId(defaultParentId);
    setLocalError(null);
    window.setTimeout(() => idInputRef.current?.focus(), 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, defaultParentId, saving, onClose]);

  if (!open) return null;

  const existingIds = new Set(graph.nodes.map((n) => n.id));
  const parentCandidates = [...graph.nodes].sort((a, b) => a.id.localeCompare(b.id));

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLocalError(null);

    const cleanId = id.trim().toLowerCase();
    if (!/^[a-z0-9_]+$/.test(cleanId)) {
      setLocalError("ID chỉ được dùng chữ thường, số và dấu gạch dưới (^[a-z0-9_]+$).");
      return;
    }
    if (existingIds.has(cleanId)) {
      setLocalError(`Node ID '${cleanId}' đã tồn tại trong arch/graph.yaml.`);
      return;
    }
    if (!title.trim() || !summary.trim()) {
      setLocalError("Tiêu đề và mô tả ngắn không được để trống.");
      return;
    }

    const invariants = invariant.trim()
      ? invariant
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean)
      : ["Verified via arch validate in EMLP-P05 Control Plane."];

    const newNode: ArchNode = {
      id: cleanId,
      type: nodeType,
      title: title.trim(),
      summary: summary.trim(),
      owner,
      state,
      trust_zone: trustZone,
      data_classification: classification,
      code_paths: [],
      security_invariants: invariants,
    };

    if (nodeType === "feedback_item" && checklistText.trim()) {
      newNode.checklist = checklistText
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .map((item, idx) => ({
          id: `${cleanId.toUpperCase()}-${String(idx + 1).padStart(2, "0")}`,
          item,
          status: "OPEN" as const,
        }));
    }

    await onSubmit(
      newNode,
      parentId,
      nodeType === "feedback_item" && blocksRoot ? "root_e2e_output" : null
    );
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saving) onClose();
      }}
    >
      <div
        className="modal-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-node-modal-title"
      >
        <div className="modal-header">
          <h2 id="add-node-modal-title">Thêm ghi chú Mentor / Tính năng mới</h2>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            disabled={saving}
            aria-label="Đóng hộp thoại thêm node"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="modal-form">
          {(localError || serverError) && (
            <div className="error-box" role="alert">
              {localError ?? serverError}
            </div>
          )}

          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="node-type-select">Loại node</label>
              <select
                id="node-type-select"
                value={nodeType}
                onChange={(e) => {
                  const next = e.target.value as NodeType;
                  setNodeType(next);
                  if (next === "feedback_item") {
                    setParentId("cluster_governance_control");
                    setTrustZone("DEV_CONTROL_PLANE");
                    setClassification("PUBLIC");
                  }
                }}
              >
                {CREATABLE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="node-parent-select">Node cha (cạnh decomposes_into)</label>
              <select
                id="node-parent-select"
                value={parentId}
                onChange={(e) => setParentId(e.target.value)}
              >
                {parentCandidates.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.id} ({n.type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="node-id-input">Node ID (snake_case)</label>
              <input
                ref={idInputRef}
                id="node-id-input"
                type="text"
                value={id}
                onChange={(e) => setId(e.target.value)}
                placeholder={
                  nodeType === "feedback_item" ? "fb_mentor_w2" : "mod_new_feature"
                }
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="node-title-input">Tiêu đề hiển thị</label>
              <input
                id="node-title-input"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Góp ý Mentor Tuần 2..."
                required
              />
            </div>
          </div>

          <div className="form-field">
            <label htmlFor="node-summary-input">Mô tả ngắn (Summary)</label>
            <textarea
              id="node-summary-input"
              rows={2}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Mô tả mục tiêu hoặc nội dung góp ý..."
              required
            />
          </div>

          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="node-owner-select">Phụ trách (Owner)</label>
              <select
                id="node-owner-select"
                value={owner}
                onChange={(e) => setOwner(e.target.value as Owner)}
              >
                <option value="nhan">nhan (Nhân)</option>
                <option value="chau">chau (Châu)</option>
                <option value="shared">shared</option>
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="node-state-select">Trạng thái (State)</label>
              <select
                id="node-state-select"
                value={state}
                onChange={(e) => setState(e.target.value as NodeState)}
              >
                <option value="DRAFT">DRAFT</option>
                <option value="ACTIVE">ACTIVE</option>
              </select>
            </div>
          </div>

          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="node-zone-select">Vùng tin cậy (Trust Zone)</label>
              <select
                id="node-zone-select"
                value={trustZone}
                onChange={(e) => setTrustZone(e.target.value as TrustZone)}
              >
                {TRUST_ZONES.map((z) => (
                  <option key={z} value={z}>
                    {z}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="node-class-select">Phân loại dữ liệu</label>
              <select
                id="node-class-select"
                value={classification}
                onChange={(e) =>
                  setClassification(e.target.value as DataClassification)
                }
              >
                {DATA_CLASSIFICATIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-field">
            <label htmlFor="node-invariants-input">
              Security Invariants (mỗi dòng 1 quy tắc)
            </label>
            <textarea
              id="node-invariants-input"
              rows={2}
              value={invariant}
              onChange={(e) => setInvariant(e.target.value)}
              placeholder="Ví dụ: Không truyền dữ liệu PII qua LLM boundary."
            />
          </div>

          {nodeType === "feedback_item" && (
            <>
              <div className="form-field">
                <label htmlFor="node-checklist-input">
                  Checklist góp ý (mỗi dòng 1 mục, tùy chọn)
                </label>
                <textarea
                  id="node-checklist-input"
                  rows={2}
                  value={checklistText}
                  onChange={(e) => setChecklistText(e.target.value)}
                  placeholder="Kiểm tra thêm bộ lọc thời gian cho Feature Store..."
                />
              </div>

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={blocksRoot}
                  onChange={(e) => setBlocksRoot(e.target.checked)}
                />
                <span>
                  Gắn cạnh <code>blocks</code> vào <code>root_e2e_output</code>
                </span>
              </label>
            </>
          )}

          <div className="modal-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={onClose}
              disabled={saving}
            >
              Hủy
            </button>
            <button type="submit" className="btn-primary" disabled={saving}>
              <Plus size={15} />
              <span>{saving ? "Đang lưu vào graph.yaml..." : "Lưu vào arch/graph.yaml"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
