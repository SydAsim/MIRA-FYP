import React from "react";
import type { ProblemDetails } from "../lib/types";

interface ProblemDetailsPanelProps {
  problem: ProblemDetails;
}

export const ProblemDetailsPanel: React.FC<ProblemDetailsPanelProps> = ({ problem }) => {
  return (
    <div
      style={{
        backgroundColor: "#FEF2F2",
        border: "1px solid #FECACA",
        borderRadius: "8px",
        padding: "16px",
        marginTop: "16px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "8px", color: "#991B1B" }}>
        <span style={{ fontWeight: 700, fontSize: "15px" }}>RFC 9457 Error ({problem.status})</span>
        <span>•</span>
        <span style={{ fontWeight: 600 }}>{problem.title}</span>
      </div>
      <p style={{ margin: "8px 0", fontSize: "13px", color: "#7F1D1D" }}>{problem.detail}</p>
      <div
        style={{
          fontFamily: "JetBrains Mono, monospace",
          fontSize: "11px",
          color: "#991B1B",
          marginTop: "8px",
          borderTop: "1px solid #FCA5A5",
          paddingTop: "8px",
        }}
      >
        <div>Type: {problem.type}</div>
        <div>Instance: {problem.instance}</div>
        <div>Trace ID: {problem.trace_id}</div>
      </div>
    </div>
  );
};
