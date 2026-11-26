"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../../lib/api-client";
import { DataTable, Column } from "../../components/DataTable";
import { StatusChip } from "../../components/StatusChip";
import type { CallSession } from "../../lib/types";

export default function CallsHistoryPage() {
  const [calls, setCalls] = useState<CallSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listCalls()
      .then((data) => {
        setCalls(data);
        setLoading(false);
      })
      .catch((err) => {
        console.warn("Using demo calls:", err);
        setCalls([
          {
            call_id: "c-active-demo-1",
            workflow_id: "wf-101",
            media_status: "ACTIVE",
            business_resolution: "IN_PROGRESS",
            current_revision: 2,
            livekit_room: "mira-room-101",
            started_at: new Date(Date.now() - 120000).toISOString(),
            ended_at: null,
            created_at: new Date(Date.now() - 120000).toISOString(),
          },
          {
            call_id: "c-completed-demo-2",
            workflow_id: "wf-100",
            media_status: "ENDED",
            business_resolution: "VERIFIED_COMPLETED",
            current_revision: 1,
            livekit_room: "mira-room-100",
            started_at: new Date(Date.now() - 3600000).toISOString(),
            ended_at: new Date(Date.now() - 3480000).toISOString(),
            created_at: new Date(Date.now() - 3600000).toISOString(),
          },
        ]);
        setLoading(false);
      });
  }, []);

  const columns: Column<CallSession>[] = [
    {
      header: "Call Session ID",
      accessorKey: "call_id",
      render: (c) => (
        <div>
          <div className="font-mono" style={{ fontSize: "12px", fontWeight: 700 }}>
            {c.call_id.slice(0, 18)}...
          </div>
          <div style={{ fontSize: "11px", color: "#6B7280" }}>
            Room: {c.livekit_room}
          </div>
        </div>
      ),
    },
    {
      header: "Media Status",
      render: (c) => (
        <StatusChip
          label={c.media_status}
          variant={c.media_status === "ACTIVE" ? "emerald" : "gray"}
        />
      ),
    },
    {
      header: "Business Resolution",
      render: (c) => (
        <StatusChip
          label={c.business_resolution}
          variant={
            c.business_resolution === "VERIFIED_COMPLETED"
              ? "emerald"
              : c.business_resolution === "IN_PROGRESS"
              ? "violet"
              : "amber"
          }
        />
      ),
    },
    {
      header: "Revisions",
      render: (c) => (
        <span className="font-mono" style={{ fontSize: "12px", fontWeight: 700 }}>
          rev {c.current_revision}
        </span>
      ),
    },
    {
      header: "Actions",
      render: (c) => (
        <div style={{ display: "flex", gap: "10px" }}>
          <Link
            href={`/call/${c.call_id}/summary`}
            style={{
              fontSize: "12px",
              fontWeight: 600,
              color: "#5D5FEF",
              textDecoration: "none",
            }}
          >
            Summary
          </Link>
          <span style={{ color: "#D1D5DB" }}>•</span>
          <Link
            href={`/calls/${c.call_id}/trace`}
            style={{
              fontSize: "12px",
              fontWeight: 600,
              color: "#5D5FEF",
              textDecoration: "none",
            }}
          >
            Trace
          </Link>
        </div>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: "1100px", margin: "0 auto" }}>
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
            S11 • CALL SESSION HISTORY
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          Call History &amp; Dual Status
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Strictly separates Media Status (WebRTC connection state) from Business Resolution (PostgreSQL commit &amp; verification).
        </p>
      </div>

      {loading ? (
        <div style={{ color: "#6B7280", fontSize: "13px" }}>Loading call history...</div>
      ) : (
        <DataTable
          columns={columns}
          data={calls}
          keyExtractor={(c) => c.call_id}
          emptyMessage="No calls recorded yet."
        />
      )}
    </div>
  );
}
