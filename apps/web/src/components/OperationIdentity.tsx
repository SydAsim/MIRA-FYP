import React from "react";

interface OperationIdentityProps {
  operationId: string;
  idempotencyKey?: string;
  requestHash?: string;
}

export const OperationIdentity: React.FC<OperationIdentityProps> = ({
  operationId,
  idempotencyKey,
  requestHash,
}) => {
  return (
    <div
      style={{
        fontFamily: "JetBrains Mono, monospace",
        fontSize: "11px",
        color: "#4B5563",
        backgroundColor: "#F9FAFB",
        padding: "8px",
        borderRadius: "6px",
        border: "1px solid #E5E7EB",
      }}
    >
      <div style={{ display: "flex", gap: "8px" }}>
        <span style={{ fontWeight: 600, color: "#111827" }}>Op ID:</span>
        <span>{operationId}</span>
      </div>
      {idempotencyKey && (
        <div style={{ display: "flex", gap: "8px", marginTop: "2px" }}>
          <span style={{ fontWeight: 600, color: "#111827" }}>Idemp Key:</span>
          <span>{idempotencyKey}</span>
        </div>
      )}
      {requestHash && (
        <div style={{ display: "flex", gap: "8px", marginTop: "2px" }}>
          <span style={{ fontWeight: 600, color: "#111827" }}>Hash:</span>
          <span>{requestHash.slice(0, 16)}...</span>
        </div>
      )}
    </div>
  );
};
