import { memo } from "react";
import type { Node, NodeProps } from "@xyflow/react";
import type { TrustZoneGroupData } from "../utils/elkLayout";

function TrustZoneGroupNodeComponent({ data }: NodeProps<Node<TrustZoneGroupData>>) {
  return (
    <div
      className="trust-zone-group"
      style={{
        borderColor: data.border,
        backgroundColor: data.bg,
      }}
    >
      <div
        className="trust-zone-label"
        style={{
          color: data.badgeText,
          borderColor: data.border,
        }}
      >
        <span>{data.label}</span>
        <span className="trust-zone-count">{data.nodeCount}</span>
      </div>
    </div>
  );
}

export const TrustZoneGroupNode = memo(TrustZoneGroupNodeComponent);
