import React from "react";
import type { ProblemDetails } from "../lib/types";

interface ConflictDialogProps {
  isOpen: boolean;
  problem: ProblemDetails | null;
  onClose: () => void;
  onReload: () => void;
}

export const ConflictDialog: React.FC<ConflictDialogProps> = ({
  isOpen,
  problem,
  onClose,
  onReload,
}) => {
  if (!isOpen || !problem) return null;

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        backgroundColor: "rgba(17, 24, 39, 0.6)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 9999,
      }}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="conflict-title"
        style={{
          backgroundColor: "#FFFFFF",
          borderRadius: "8px",
          width: "100%",
          maxWidth: "500px",
          padding: "24px",
          boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)",
          border: "1px solid #FCA5A5",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}>
          <span
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              width: "36px",
              height: "36px",
              borderRadius: "50%",
              backgroundColor: "#FEF2F2",
              color: "#DC2626",
              fontSize: "18px",
              fontWeight: "bold",
            }}
          >
            !
          </span>
          <h2
            id="conflict-title"
            style={{ margin: 0, fontSize: "18px", fontWeight: 700, color: "#111827" }}
          >
            {problem.title || "409 Resource Conflict"}
          </h2>
        </div>

        <p style={{ margin: "0 0 16px 0", fontSize: "14px", color: "#4B5563", lineHeight: 1.5 }}>
          {problem.detail ||
            "The resource was modified by another transaction or concurrent revision while your request was in flight."}
        </p>

        <div
          style={{
            fontFamily: "JetBrains Mono, monospace",
            fontSize: "12px",
            backgroundColor: "#F9FAFB",
            border: "1px solid #E5E7EB",
            borderRadius: "6px",
            padding: "12px",
            marginBottom: "20px",
          }}
        >
          {problem.expected_version !== undefined && (
            <div>Expected Resource Version: {problem.expected_version}</div>
          )}
          {problem.current_version !== undefined && (
            <div>Current Database Version: {problem.current_version}</div>
          )}
          {problem.expected_revision !== undefined && (
            <div>Expected Intent Revision: {problem.expected_revision}</div>
          )}
          {problem.current_revision !== undefined && (
            <div>Current Intent Revision: {problem.current_revision}</div>
          )}
          <div style={{ marginTop: "4px", color: "#9CA3AF" }}>Instance: {problem.instance}</div>
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: "12px" }}>
          <button
            onClick={onClose}
            style={{
              padding: "8px 16px",
              borderRadius: "6px",
              border: "1px solid #D1D5DB",
              backgroundColor: "#FFFFFF",
              color: "#374151",
              fontSize: "14px",
              fontWeight: 500,
              cursor: "pointer",
            }}
          >
            Dismiss
          </button>
          <button
            onClick={onReload}
            style={{
              padding: "8px 16px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "#5D5FEF",
              color: "#FFFFFF",
              fontSize: "14px",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            Refetch Authoritative State
          </button>
        </div>
      </div>
    </div>
  );
};
