import { useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  FileJson,
  Lock,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import type { ArchNode, SliceResponse } from "../types/graph";
import type { BlastRadiusResult } from "../utils/blastRadius";

interface InspectorPanelProps {
  selectedNode: ArchNode | null;
  blastRadius: BlastRadiusResult | null;
  mentorMode: boolean;
  viewMode: "mindmap" | "dag";
  sliceResult: SliceResponse | null;
  sliceLoading: boolean;
  sliceError: string | null;
  onOpenContract: (node: ArchNode) => void;
  onCopySlice: (nodeId: string, role: "coder" | "reviewer") => Promise<boolean>;
}

export function InspectorPanel({
  selectedNode,
  blastRadius,
  mentorMode,
  viewMode,
  sliceResult,
  sliceLoading,
  sliceError,
  onOpenContract,
  onCopySlice,
}: InspectorPanelProps) {
  const [sliceRole, setSliceRole] = useState<"coder" | "reviewer">("coder");
  const [copiedNotice, setCopiedNotice] = useState(false);

  if (!selectedNode) {
    return (
      <aside className="inspector-panel" aria-label="Chi tiết node">
        <div className="inspector-empty">
          <h3>Chưa chọn node nào</h3>
          <p>
            {viewMode === "mindmap"
              ? "Bấm vào một node trên Mindmap để xem chi tiết. Khi bật Mentor Mode, bấm vào node Contract để mở ngăn xem JSON mẫu."
              : "Bấm vào bất kỳ node nào trên đồ thị để mô phỏng Blast-Radius 1–2 hop và sao chép gói ngữ cảnh arch slice."}
          </p>
        </div>
      </aside>
    );
  }

  const isLocked =
    selectedNode.state === "FROZEN" || selectedNode.state === "IMMUTABLE_FROZEN";

  const handleCopyClick = async () => {
    const ok = await onCopySlice(selectedNode.id, sliceRole);
    if (ok) {
      setCopiedNotice(true);
      window.setTimeout(() => setCopiedNotice(false), 2200);
    }
  };

  return (
    <aside className="inspector-panel" aria-label="Chi tiết node và Blast Radius">
      <div className="inspector-header">
        <div className="inspector-kicker">
          {selectedNode.type === "security_gate" && (
            <ShieldCheck size={14} className="shield-icon" />
          )}
          {isLocked && <Lock size={13} />}
          <span>{selectedNode.type}</span>
          <span>·</span>
          <span>{selectedNode.owner}</span>
        </div>
        <h2>{selectedNode.title}</h2>
        <code className="inspector-id">{selectedNode.id}</code>
      </div>

      <p className="inspector-summary">{selectedNode.summary}</p>

      <dl className="meta-dl">
        <div>
          <dt>State</dt>
          <dd>{selectedNode.state}</dd>
        </div>
        <div>
          <dt>Trust Zone</dt>
          <dd>{selectedNode.trust_zone}</dd>
        </div>
        <div>
          <dt>Classification</dt>
          <dd>{selectedNode.data_classification}</dd>
        </div>
      </dl>

      {selectedNode.type === "contract" && selectedNode.example_file && (
        <button
          type="button"
          className="btn-secondary full-width"
          onClick={() => onOpenContract(selectedNode)}
        >
          <FileJson size={15} />
          <span>Xem JSON mẫu ({selectedNode.example_file.split("/").pop()})</span>
        </button>
      )}

      {!mentorMode && selectedNode.code_paths.length > 0 && (
        <section className="inspector-section">
          <h3>Code Paths</h3>
          <ul className="code-path-list">
            {selectedNode.code_paths.map((p) => (
              <li key={p}>
                <code>{p}</code>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!mentorMode && selectedNode.schema_sha256 && (
        <section className="inspector-section">
          <h3>Contract SHA-256</h3>
          <code className="sha-code">{selectedNode.schema_sha256}</code>
        </section>
      )}

      {selectedNode.security_invariants.length > 0 && (
        <section className="inspector-section">
          <h3>Security Invariants</h3>
          <ul className="invariant-list">
            {selectedNode.security_invariants.map((inv) => (
              <li key={inv}>{inv}</li>
            ))}
          </ul>
        </section>
      )}

      {selectedNode.checklist && selectedNode.checklist.length > 0 && (
        <section className="inspector-section">
          <h3>Mentor Checklist</h3>
          <ul className="checklist-list">
            {selectedNode.checklist.map((entry) => (
              <li key={entry.id}>
                <span className={`check-status status-${entry.status.toLowerCase()}`}>
                  {entry.status}
                </span>{" "}
                <strong>{entry.id}:</strong> {entry.item}
              </li>
            ))}
          </ul>
        </section>
      )}

      {viewMode === "dag" && blastRadius && (
        <section className="inspector-section blast-summary-box">
          <h3>Blast-Radius Simulator (1–2 Hops)</h3>

          <div className="blast-group">
            <div className="blast-group-label affected">
              <AlertTriangle size={13} />
              <span>
                Downstream bị ảnh hưởng ({blastRadius.affectedDownstream.length})
              </span>
            </div>
            {blastRadius.affectedDownstream.length === 0 ? (
              <p className="muted-sm">Không có node downstream.</p>
            ) : (
              <ul className="tag-list">
                {blastRadius.affectedDownstream.map((n) => (
                  <li key={n.id} className="tag-orange">
                    {n.id}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="blast-group">
            <div className="blast-group-label affected">
              <AlertTriangle size={13} />
              <span>Test Cases cần chạy ({blastRadius.affectedTests.length})</span>
            </div>
            {blastRadius.affectedTests.length === 0 ? (
              <p className="muted-sm">Chưa có test_case liên kết.</p>
            ) : (
              <ul className="tag-list">
                {blastRadius.affectedTests.map((t) => (
                  <li key={t.id} className="tag-orange">
                    {t.id} {t.test_ids ? `[${t.test_ids.join(",")}]` : ""}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="blast-group">
            <div className="blast-group-label frozen">
              <Lock size={13} />
              <span>
                Vùng FROZEN không được chạm ({blastRadius.frozenNeighbors.length})
              </span>
            </div>
            {blastRadius.frozenNeighbors.length === 0 ? (
              <p className="muted-sm">Không có vùng khóa xung quanh.</p>
            ) : (
              <ul className="tag-list">
                {blastRadius.frozenNeighbors.map((f) => (
                  <li key={f.id} className="tag-gray">
                    <Lock size={10} /> {f.id}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      )}

      <section className="inspector-section slice-box">
        <div className="section-row">
          <h3>
            <Terminal size={14} /> Context Slicer
          </h3>
          <select
            aria-label="Vai trò arch slice"
            value={sliceRole}
            onChange={(e) => setSliceRole(e.target.value as "coder" | "reviewer")}
            className="role-select"
          >
            <option value="coder">role: coder</option>
            <option value="reviewer">role: reviewer</option>
          </select>
        </div>

        <button
          type="button"
          className="btn-primary full-width"
          onClick={handleCopyClick}
          disabled={sliceLoading}
        >
          {copiedNotice ? <Check size={15} /> : <Copy size={15} />}
          <span>
            {sliceLoading
              ? "Đang cắt lát ngữ cảnh..."
              : copiedNotice
                ? "Đã copy vào Clipboard!"
                : "Copy arch slice Context"}
          </span>
        </button>

        {sliceError && (
          <div className="error-box" role="alert">
            {sliceError}
          </div>
        )}

        {sliceResult && sliceResult.node_id === selectedNode.id && (
          <div className="slice-preview-meta" aria-live="polite">
            <span>
              ~{sliceResult.est_tokens} tokens · {sliceResult.chars} chars (
              {sliceResult.role})
            </span>
            <details>
              <summary>Xem trước gói ngữ cảnh</summary>
              <pre className="slice-preview">
                <code>{sliceResult.content}</code>
              </pre>
            </details>
          </div>
        )}
      </section>
    </aside>
  );
}
