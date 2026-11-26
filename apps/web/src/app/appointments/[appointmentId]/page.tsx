"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, ApiConflictError } from "../../../lib/api-client";
import { StatusChip } from "../../../components/StatusChip";
import { ConflictDialog } from "../../../components/ConflictDialog";
import type { AppointmentDetail, ProblemDetails } from "../../../lib/types";

export default function AppointmentDetailPage() {
  const params = useParams();
  const appointmentId = typeof params.appointmentId === "string" ? params.appointmentId : "demo";

  const [detail, setDetail] = useState<AppointmentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [conflictProblem, setConflictProblem] = useState<ProblemDetails | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadDetail = () => {
    setLoading(true);
    api
      .getAppointmentDetail(appointmentId)
      .then((data) => {
        setDetail(data);
        setLoading(false);
      })
      .catch((err) => {
        console.warn("Using demo appointment detail:", err);
        setDetail({
          id: appointmentId,
          ticket_id: "t-12345",
          resident_id: "res-1",
          resident_name: "Tariq Mahmood",
          unit_number: "4B",
          contractor_id: "ctr-778",
          slot_start: "2026-11-27T16:00:00Z",
          slot_end: "2026-11-27T17:00:00Z",
          iana_timezone: "Asia/Karachi",
          status: "CONFIRMED",
          lock_version: 2,
          created_at: new Date(Date.now() - 7200000).toISOString(),
          effect_ledger: [
            {
              id: "eff-1",
              operation_id: "op-create-3pm",
              effect_action: "CREATE",
              target_type: "APPOINTMENT",
              created_at: new Date(Date.now() - 3600000).toISOString(),
            },
            {
              id: "eff-2",
              operation_id: "op-reschedule-4pm",
              effect_action: "RESCHEDULE",
              target_type: "APPOINTMENT",
              created_at: new Date(Date.now() - 1800000).toISOString(),
            },
          ],
        });
        setLoading(false);
      });
  };

  useEffect(() => {
    loadDetail();
  }, [appointmentId]);

  const handleCancel = async () => {
    if (!detail || isCancelling) return;
    setIsCancelling(true);
    setActionMessage(null);

    try {
      await api.cancelAppointment(detail.id, {
        expected_resource_version: detail.lock_version,
      });
      setActionMessage("Appointment cancelled successfully.");
      loadDetail();
    } catch (err: unknown) {
      if (err instanceof ApiConflictError) {
        setConflictProblem(err.problem);
      } else {
        setActionMessage(err instanceof Error ? err.message : "Failed to cancel");
      }
    } finally {
      setIsCancelling(false);
    }
  };

  if (loading) {
    return <div style={{ color: "#6B7280", padding: "20px" }}>Loading appointment details...</div>;
  }

  if (!detail) {
    return <div style={{ color: "#DC2626", padding: "20px" }}>Appointment not found.</div>;
  }

  return (
    <div style={{ maxWidth: "900px", margin: "0 auto" }}>
      <div style={{ marginBottom: "20px" }}>
        <Link
          href="/appointments"
          style={{ fontSize: "13px", color: "#5D5FEF", textDecoration: "none", fontWeight: 600 }}
        >
          ← Back to Appointments
        </Link>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", marginTop: "8px" }}>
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
            S07 • APPOINTMENT DETAIL & AUDIT
          </span>
          <span className="font-mono" style={{ fontSize: "12px", color: "#6B7280" }}>
            ID: {detail.id}
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: "8px 0 0 0" }}>
          Appointment Audit &amp; Effect Ledger
        </h1>
      </div>

      {actionMessage && (
        <div
          style={{
            padding: "12px 16px",
            backgroundColor: "#EFF6FF",
            border: "1px solid #BFDBFE",
            borderRadius: "6px",
            color: "#1E40AF",
            fontSize: "13px",
            marginBottom: "16px",
          }}
        >
          {actionMessage}
        </div>
      )}

      {/* Main Details Card */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "24px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          marginBottom: "20px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "16px" }}>
          <div>
            <div style={{ fontSize: "18px", fontWeight: 700, color: "#111827" }}>
              {detail.resident_name} (Unit {detail.unit_number})
            </div>
            <div style={{ fontSize: "13px", color: "#4B5563", marginTop: "4px" }}>
              Timezone: {detail.iana_timezone} • Ticket:{" "}
              <span className="font-mono">{detail.ticket_id}</span>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <StatusChip
              label={detail.status}
              variant={detail.status === "CONFIRMED" ? "emerald" : "amber"}
            />
            <span
              style={{
                fontFamily: "JetBrains Mono, monospace",
                fontWeight: 700,
                fontSize: "12px",
                padding: "4px 8px",
                borderRadius: "4px",
                backgroundColor: "#F3F4F6",
                color: "#1F2937",
              }}
            >
              lock_version: {detail.lock_version}
            </span>
          </div>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "12px",
            padding: "16px",
            backgroundColor: "#F9FAFB",
            borderRadius: "8px",
            border: "1px solid #E5E7EB",
            marginBottom: "16px",
          }}
        >
          <div>
            <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>SLOT START (UTC)</div>
            <div className="font-mono" style={{ fontSize: "13px", fontWeight: 600 }}>
              {detail.slot_start}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>SLOT END (UTC)</div>
            <div className="font-mono" style={{ fontSize: "13px", fontWeight: 600 }}>
              {detail.slot_end}
            </div>
          </div>
        </div>

        {detail.status !== "CANCELLED" && (
          <button
            onClick={handleCancel}
            disabled={isCancelling}
            style={{
              padding: "8px 16px",
              borderRadius: "6px",
              border: "1px solid #FCA5A5",
              backgroundColor: "#FEF2F2",
              color: "#DC2626",
              fontSize: "13px",
              fontWeight: 600,
              cursor: isCancelling ? "not-allowed" : "pointer",
            }}
          >
            {isCancelling ? "Cancelling..." : "Cancel Appointment (Sends lock_version)"}
          </button>
        )}
      </div>

      {/* Effect Ledger Audit Trail */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "24px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
        }}
      >
        <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "8px" }}>
          Effect Ledger (Append-Only Audit Trail)
        </div>
        <p style={{ fontSize: "13px", color: "#6B7280", margin: "0 0 16px 0" }}>
          Invariant 4 &amp; 8: Prior effects are never overwritten or deleted. Compensation records are preserved permanently.
        </p>

        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {detail.effect_ledger.map((entry) => (
            <div
              key={entry.id}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "10px 14px",
                border: "1px solid #E5E7EB",
                borderRadius: "6px",
                backgroundColor: "#F9FAFB",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                <span
                  style={{
                    fontFamily: "JetBrains Mono, monospace",
                    fontWeight: 700,
                    fontSize: "12px",
                    color: entry.effect_action === "CREATE" ? "#059669" : "#5D5FEF",
                  }}
                >
                  {entry.effect_action}
                </span>
                <span className="font-mono" style={{ fontSize: "11px", color: "#6B7280" }}>
                  op: {entry.operation_id || "direct-mutation"}
                </span>
              </div>
              <span style={{ fontSize: "11px", color: "#9CA3AF" }}>
                {new Date(entry.created_at).toLocaleString()}
              </span>
            </div>
          ))}
        </div>
      </div>

      <ConflictDialog
        isOpen={Boolean(conflictProblem)}
        problem={conflictProblem}
        onClose={() => setConflictProblem(null)}
        onReload={() => {
          setConflictProblem(null);
          loadDetail();
        }}
      />
    </div>
  );
}
