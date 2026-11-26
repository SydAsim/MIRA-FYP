import React from "react";
import { StatusChip } from "./StatusChip";

interface ThreeValuedResultProps {
  result: "SATISFIED" | "VIOLATED" | "UNKNOWN";
  evidenceSource?: string | null;
  observedVersion?: number | null;
}

export const ThreeValuedResult: React.FC<ThreeValuedResultProps> = ({
  result,
  evidenceSource,
  observedVersion,
}) => {
  if (result === "SATISFIED") {
    return (
      <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
        <StatusChip label="SATISFIED" variant="emerald" icon="✓" />
        {evidenceSource && (
          <span style={{ fontSize: "11px", color: "#6B7280" }}>
            via {evidenceSource} {observedVersion !== undefined && `(v${observedVersion})`}
          </span>
        )}
      </span>
    );
  }
  if (result === "VIOLATED") {
    return (
      <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
        <StatusChip label="VIOLATED" variant="red" icon="✗" />
        {evidenceSource && (
          <span style={{ fontSize: "11px", color: "#6B7280" }}>
            via {evidenceSource}
          </span>
        )}
      </span>
    );
  }
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
      <StatusChip label="UNKNOWN" variant="amber" icon="⏳" />
      <span style={{ fontSize: "11px", color: "#92400E" }}>
        reconciling / unverified
      </span>
    </span>
  );
};
