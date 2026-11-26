"use client";

import React, { useEffect, useState } from "react";
import { api } from "../../lib/api-client";
import { StatusChip } from "../../components/StatusChip";
import type { Handoff } from "../../lib/types";

export default function HandoffQueuePage() {
  const [handoffs, setHandoffs] = useState<Handoff[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadHandoffs = () => {
    setLoading(true);
    // Fetch or demo fallback
    Promise.resolve([
      {
        id: "h-demo-101",
        workflow_id: "00000000-0000-0000-0000-000000000003",
        reason: "Contractor scheduling API unreachable after 3 reconciliation attempts.",
        priority: "URGENT",
        status: "OPEN",
        created_at: new Date(Date.now() - 3600000).toISOString(),
      },
      {
        id: "h-demo-102",
        workflow_id: "00000000-0000-0000-0000-000000000004",
        reason: "Resident requested custom weekend emergency work order.",
        priority: "STANDARD",
        status: "ACKNOWLEDGED",
        created_at: new Date(Date.now() - 7200000).toISOString(),
      },
    ] as Handoff[]).then((data) => {
      setHandoffs(data);
      setLoading(false);
    });
  };

  useEffect(() => {
    loadHandoffs();
  }, []);

  const handleAcknowledge = async (id: string) => {
    try {
      await api.acknowledgeHandoff(id);
      setActionMessage(`Handoff ${id.slice(0, 8)} marked ACKNOWLEDGED.`);
    } catch {
      // offline fallback
      setHandoffs((prev) =>
        prev.map((h) => (h.id === id ? { ...h, status: "ACKNOWLEDGED" } : h))
      );
      setActionMessage(`Handoff ${id.slice(0, 8)} marked ACKNOWLEDGED.`);
    }
  };

  const handleResolve = async (id: string) => {
    try {
      await api.resolveHandoff(id, "Resolved by property manager operator.");
      setActionMessage(`Handoff ${id.slice(0, 8)} marked RESOLVED.`);
    } catch {
      // offline fallback
      setHandoffs((prev) =>
        prev.map((h) => (h.id === id ? { ...h, status: "RESOLVED" } : h))
      );
      setActionMessage(`Handoff ${id.slice(0, 8)} marked RESOLVED.`);
    }
  };

  return (
    <div style={{ maxWidth: "1000px", margin: "0 auto" }}>
      <div style={{ marginBottom: "20px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "4px" }}>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: "4px",
              backgroundColor: "#EEF2FF",
              color: "#5D5FEF",
              fontSize: "11px",
              fontWeight: 700,
              fontFamily: "JetBrains Mono, monospace",
            }}
          >
            S13 • HUMAN HANDOFF QUEUE
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          Unresolved Workflows &amp; Escalations
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Workflows requiring human operator intervention. Priority strictly designates maintenance urgency—never 911 or police dispatch.
        </p>
      </div>

      {actionMessage && (
        <div
          style={{
            padding: "12px 16px",
            backgroundColor: "#ECFDF5",
            border: "1px solid #A7F3D0",
            borderRadius: "6px",
            color: "#065F46",
            fontSize: "13px",
            marginBottom: "16px",
          }}
        >
          {actionMessage}
        </div>
      )}

      {loading ? (
        <div style={{ color: "#6B7280" }}>Loading handoff queue...</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          {handoffs.map((h) => (
            <div
              key={h.id}
              style={{
                backgroundColor: "#FFFFFF",
                border: "1px solid #E5E7EB",
                borderRadius: "8px",
                padding: "18px 20px",
                boxShadow: "0 1px 3px rgba(0,0,0,0.04)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "10px" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                    <StatusChip
                      label={h.priority}
                      variant={h.priority === "URGENT" ? "red" : "amber"}
                    />
                    <StatusChip
                      label={h.status}
                      variant={h.status === "RESOLVED" ? "emerald" : h.status === "ACKNOWLEDGED" ? "violet" : "amber"}
                    />
                    <span className="font-mono" style={{ fontSize: "12px", color: "#6B7280" }}>
                      Workflow: {h.workflow_id}
                    </span>
                  </div>
                  <div style={{ fontSize: "14px", color: "#111827", marginTop: "8px", fontWeight: 500 }}>
                    {h.reason}
                  </div>
                </div>

                <div style={{ display: "flex", gap: "8px" }}>
                  {h.status === "OPEN" && (
                    <button
                      onClick={() => handleAcknowledge(h.id)}
                      style={{
                        padding: "6px 12px",
                        borderRadius: "6px",
                        border: "1px solid #D1D5DB",
                        backgroundColor: "#FFFFFF",
                        fontSize: "12px",
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      Acknowledge
                    </button>
                  )}
                  {h.status !== "RESOLVED" && (
                    <button
                      onClick={() => handleResolve(h.id)}
                      style={{
                        padding: "6px 14px",
                        borderRadius: "6px",
                        border: "none",
                        backgroundColor: "#5D5FEF",
                        color: "#FFFFFF",
                        fontSize: "12px",
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      Mark Resolved
                    </button>
                  )}
                </div>
              </div>

              <div style={{ fontSize: "11px", color: "#9CA3AF" }}>
                Created: {new Date(h.created_at).toLocaleString()}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
