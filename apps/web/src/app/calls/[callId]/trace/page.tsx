"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "../../../../lib/api-client";
import { EventTimeline } from "../../../../components/EventTimeline";
import { StatusChip } from "../../../../components/StatusChip";
import { ThreeValuedResult } from "../../../../components/ThreeValuedResult";
import type { WorkflowEvent, VerificationReceipt, OperationAttempt, EvidenceItem } from "../../../../lib/types";

export default function WorkflowTracePage() {
  const params = useParams();
  const callId = typeof params.callId === "string" ? params.callId : "demo";

  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [receipt, setReceipt] = useState<VerificationReceipt | null>(null);
  const [attempts, setAttempts] = useState<OperationAttempt[]>([]);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const replayCommand = `python -m research.replay.runner --call-id ${callId} --verify-oracle`;

  useEffect(() => {
    // Attempt to load events for workflow
    api
      .getWorkflowEvents(callId)
      .then((data: WorkflowEvent[]) => {
        setEvents(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        console.warn("Using demo workflow trace events:", err);
        setEvents([
          {
            id: "evt-1",
            sequence: 1,
            event_type: "CALL_STARTED",
            intent_revision: null,
            operation_id: null,
            payload: { room: "mira-room-101", caller: "+923001234567" },
            created_at: new Date(Date.now() - 120000).toISOString(),
          },
          {
            id: "evt-2",
            sequence: 2,
            event_type: "INTENT_REVISION_COMMITTED",
            intent_revision: 1,
            operation_id: null,
            payload: { slot: "15:00:00Z", summary: "Plumbing repair" },
            created_at: new Date(Date.now() - 110000).toISOString(),
          },
          {
            id: "evt-3",
            sequence: 3,
            event_type: "OPERATION_PREPARED",
            intent_revision: 1,
            operation_id: "op-create-3pm",
            payload: { idempotency_key: "idemp-rev1-3pm" },
            created_at: new Date(Date.now() - 105000).toISOString(),
          },
          {
            id: "evt-4",
            sequence: 4,
            event_type: "DISPATCH_RECORDED",
            intent_revision: 1,
            operation_id: "op-create-3pm",
            payload: { provider: "SIMULATOR_HTTP", url: "http://localhost:8010/v1/appointments" },
            created_at: new Date(Date.now() - 100000).toISOString(),
          },
          {
            id: "evt-5",
            sequence: 5,
            event_type: "SPEECH_STARTED_BARGE_IN",
            intent_revision: 1,
            operation_id: null,
            payload: { utterance: "Actually wait, make that 4 PM instead!" },
            created_at: new Date(Date.now() - 95000).toISOString(),
          },
          {
            id: "evt-6",
            sequence: 6,
            event_type: "INTENT_REVISION_COMMITTED",
            intent_revision: 2,
            operation_id: null,
            payload: { slot: "16:00:00Z", change: "RESCHEDULE" },
            created_at: new Date(Date.now() - 90000).toISOString(),
          },
          {
            id: "evt-7",
            sequence: 7,
            event_type: "REPAIR_OBLIGATION_CREATED",
            intent_revision: 2,
            operation_id: "op-create-3pm",
            payload: { reason: "Stale 3 PM confirmation audio interrupted" },
            created_at: new Date(Date.now() - 85000).toISOString(),
          },
          {
            id: "evt-8",
            sequence: 8,
            event_type: "VERIFICATION_RECEIPT_ISSUED",
            intent_revision: 2,
            operation_id: "op-reschedule-4pm",
            payload: { result: "SATISFIED", evidence_source: "POSTGRES_EXCLUSION_LOCK" },
            created_at: new Date(Date.now() - 75000).toISOString(),
          },
          {
            id: "evt-9",
            sequence: 9,
            event_type: "CLAIM_PERMIT_CONSUMED",
            intent_revision: 2,
            operation_id: "op-reschedule-4pm",
            payload: { template: "CONFIRMED_SUCCESS", span: "You are confirmed for 4 PM" },
            created_at: new Date(Date.now() - 70000).toISOString(),
          },
        ]);

        setReceipt({
          id: "rcpt-demo-4pm",
          result: "SATISFIED",
          intent_revision: 2,
          observed_resource_version: 1,
          evidence_source: "POSTGRES_EXCLUSION_LOCK",
          valid_from: new Date(Date.now() - 80000).toISOString(),
          valid_until: new Date(Date.now() + 300000).toISOString(),
          invalidated_at: null,
          evidence_items: [
            {
              id: "ev-1",
              predicate_key: "slot_available",
              query_hash: "hash-4pm-nov27",
              source_version: 1,
            },
          ],
        });

        setAttempts([
          {
            attempt_no: 1,
            endpoint_url: "http://localhost:8010/v1/appointments",
            http_status: 200,
            latency_ms: 142,
            request_payload: { slot: "16:00:00Z" },
            response_payload: { status: "CONFIRMED", appointment_id: "appt-4pm" },
            created_at: new Date(Date.now() - 78000).toISOString(),
          },
        ]);

        setLoading(false);
      });
  }, [callId]);

  const handleCopyReplay = () => {
    navigator.clipboard.writeText(replayCommand);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div style={{ maxWidth: "1200px", margin: "0 auto" }}>
      {/* Title */}
      <div style={{ marginBottom: "20px" }}>
        <Link
          href="/calls"
          style={{ fontSize: "13px", color: "#5D5FEF", textDecoration: "none", fontWeight: 600 }}
        >
          ← Back to Calls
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
            S12 • MULTI-TRACK WORKFLOW TRACE &amp; REPLAY
          </span>
          <span className="font-mono" style={{ fontSize: "12px", color: "#6B7280" }}>
            Call: {callId}
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: "8px 0 0 0" }}>
          Synchronized Timeline &amp; Causal Event Trace
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Primary research and audit view displaying exact causal event sequences across PostgreSQL, voice playback, and provider synchronization.
        </p>
      </div>

      {/* Replay Command Banner */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          backgroundColor: "#1E293B",
          color: "#F8FAFC",
          borderRadius: "8px",
          padding: "12px 18px",
          marginBottom: "24px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <span style={{ fontSize: "16px" }}>⚡</span>
          <span style={{ fontSize: "13px", fontWeight: 600 }}>Deterministic CLI Replay:</span>
          <code
            style={{
              fontFamily: "JetBrains Mono, monospace",
              backgroundColor: "#0F172A",
              padding: "4px 8px",
              borderRadius: "4px",
              fontSize: "12px",
              color: "#38BDF8",
            }}
          >
            {replayCommand}
          </code>
        </div>
        <button
          onClick={handleCopyReplay}
          style={{
            padding: "6px 14px",
            borderRadius: "4px",
            backgroundColor: "#38BDF8",
            color: "#0F172A",
            border: "none",
            fontSize: "12px",
            fontWeight: 700,
            cursor: "pointer",
          }}
        >
          {copied ? "Copied!" : "Copy Command"}
        </button>
      </div>

      {/* 2-Column Layout: Multi-Track Timeline on left, Inspector on right */}
      <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: "20px" }}>
        {/* Left: Synchronized Timeline */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "16px" }}>
            Causal Event Timeline ({events.length} events)
          </div>

          {loading ? (
            <div style={{ color: "#6B7280" }}>Loading trace events...</div>
          ) : (
            <EventTimeline events={events} />
          )}
        </div>

        {/* Right: Authoritative Inspector (Receipts, Attempts, Dimensions) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
          {/* Verification Receipt Card */}
          <div
            style={{
              backgroundColor: "#FFFFFF",
              border: "1px solid #E5E7EB",
              borderRadius: "10px",
              padding: "20px",
              boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
            }}
          >
            <div style={{ fontSize: "14px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
              Authoritative Verification Receipt
            </div>

            {receipt ? (
              <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "12px" }}>
                <ThreeValuedResult
                  result={receipt.result}
                  evidenceSource={receipt.evidence_source}
                  observedVersion={receipt.observed_resource_version}
                />
                <div style={{ padding: "10px", backgroundColor: "#F9FAFB", borderRadius: "6px" }}>
                  <div>
                    <strong>Receipt ID:</strong>{" "}
                    <span className="font-mono">{receipt.id}</span>
                  </div>
                  <div>
                    <strong>Intent Revision:</strong> rev {receipt.intent_revision}
                  </div>
                  <div>
                    <strong>Valid Window:</strong> {new Date(receipt.valid_from).toLocaleTimeString()} –{" "}
                    {new Date(receipt.valid_until).toLocaleTimeString()}
                  </div>
                </div>

                <div>
                  <strong style={{ fontSize: "11px", color: "#6B7280" }}>Evidence Predicates:</strong>
                  {receipt.evidence_items.map((it: EvidenceItem) => (
                    <div
                      key={it.id}
                      style={{
                        padding: "6px 8px",
                        backgroundColor: "#F3F4F6",
                        borderRadius: "4px",
                        marginTop: "4px",
                        fontFamily: "JetBrains Mono, monospace",
                        fontSize: "11px",
                      }}
                    >
                      {it.predicate_key}: {it.query_hash} (src_ver: {it.source_version})
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div style={{ color: "#6B7280", fontSize: "13px" }}>No receipt issued for this operation.</div>
            )}
          </div>

          {/* Provider Network Attempts */}
          <div
            style={{
              backgroundColor: "#FFFFFF",
              border: "1px solid #E5E7EB",
              borderRadius: "10px",
              padding: "20px",
              boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
            }}
          >
            <div style={{ fontSize: "14px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
              Provider HTTP Attempts (Outbound)
            </div>

            {attempts.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                {attempts.map((att) => (
                  <div
                    key={att.attempt_no}
                    style={{
                      padding: "10px",
                      backgroundColor: "#F9FAFB",
                      border: "1px solid #E5E7EB",
                      borderRadius: "6px",
                      fontSize: "12px",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "4px" }}>
                      <span style={{ fontWeight: 600 }}>Attempt #{att.attempt_no}</span>
                      <StatusChip
                        label={`HTTP ${att.http_status}`}
                        variant={att.http_status === 200 ? "emerald" : "red"}
                      />
                    </div>
                    <div className="font-mono" style={{ fontSize: "11px", color: "#6B7280" }}>
                      {att.endpoint_url} ({att.latency_ms} ms)
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div style={{ color: "#6B7280", fontSize: "13px" }}>No outbound HTTP attempts recorded.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
