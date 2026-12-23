import { memo } from "react";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import {
  FileJson,
  FlaskConical,
  Lock,
  MessageSquarePlus,
  ShieldCheck,
} from "lucide-react";
import type { ArchNodeFlowData } from "../utils/elkLayout";

const OWNER_LABEL: Record<string, string> = {
  nhan: "Nhân",
  chau: "Châu",
  shared: "Shared",
};

const TYPE_LABEL: Record<string, string> = {
  output_root: "ROOT",
  cluster: "CLUSTER",
  module: "MODULE",
  contract: "CONTRACT",
  security_gate: "SECURITY GATE",
  test_case: "TEST",
  feedback_item: "FEEDBACK",
};

function ArchNodeCardComponent({ data }: NodeProps<Node<ArchNodeFlowData>>) {
  const { archNode, mentorMode, viewMode, blastRole } = data;
  const isLocked =
    archNode.state === "FROZEN" || archNode.state === "IMMUTABLE_FROZEN";
  const isSecurityGate = archNode.type === "security_gate";
  const isContract = archNode.type === "contract";

  const blastClass =
    viewMode === "dag" && blastRole !== "none" ? `blast-${blastRole}` : "";

  const stateClass = `state-${archNode.state.toLowerCase()}`;
  const ownerClass = `owner-${archNode.owner}`;
  const typeClass = `type-${archNode.type}`;

  return (
    <div
      className={`arch-node-card ${typeClass} ${stateClass} ${blastClass}`}
      data-node-id={archNode.id}
    >
      <Handle type="target" position={Position.Left} className="arch-handle" />

      <div className="arch-node-header">
        <span className="arch-type-tag">
          {isSecurityGate && mentorMode ? (
            <ShieldCheck
              size={13}
              aria-label="Security Gate Shield"
              className="shield-icon"
            />
          ) : isContract ? (
            <FileJson size={12} aria-hidden="true" />
          ) : archNode.type === "test_case" ? (
            <FlaskConical size={12} aria-hidden="true" />
          ) : archNode.type === "feedback_item" ? (
            <MessageSquarePlus size={12} aria-hidden="true" />
          ) : null}
          {TYPE_LABEL[archNode.type] ?? archNode.type}
        </span>

        <div className="arch-badges">
          <span className={`owner-badge ${ownerClass}`}>
            {OWNER_LABEL[archNode.owner] ?? archNode.owner}
          </span>
          <span className={`state-badge ${stateClass}`}>
            {isLocked && <Lock size={10} aria-label="Locked" />}
            {archNode.state === "IMMUTABLE_FROZEN" ? "IMMUTABLE" : archNode.state}
          </span>
        </div>
      </div>

      <div className="arch-node-title" title={archNode.title}>
        {archNode.title}
      </div>

      <div className="arch-node-id">{archNode.id}</div>

      {!mentorMode && (
        <div className="arch-node-tech-meta">
          {archNode.code_paths.length > 0 && (
            <span className="meta-chip" title={archNode.code_paths.join(", ")}>
              {archNode.code_paths.length} path
              {archNode.code_paths.length > 1 ? "s" : ""}
            </span>
          )}
          {archNode.schema_sha256 && (
            <span className="meta-chip mono" title={archNode.schema_sha256}>
              sha:{archNode.schema_sha256.slice(0, 8)}
            </span>
          )}
          {archNode.test_ids && archNode.test_ids.length > 0 && (
            <span className="meta-chip">{archNode.test_ids.join(", ")}</span>
          )}
        </div>
      )}

      {mentorMode && isContract && (
        <div className="mentor-hint">Bấm để xem JSON mẫu</div>
      )}

      {mentorMode && isSecurityGate && (
        <div className="mentor-shield-bar">
          <ShieldCheck size={13} aria-hidden="true" />
          <span>Cổng bảo mật bắt buộc</span>
        </div>
      )}

      <Handle type="source" position={Position.Right} className="arch-handle" />
    </div>
  );
}

export const ArchNodeCard = memo(ArchNodeCardComponent);
