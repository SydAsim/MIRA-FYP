"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "../../../../lib/api-client";
import { StatusChip } from "../../../../components/StatusChip";
import type { EvaluationRunDetail } from "../../../../lib/types";

export default function EvaluationRunDetailPage() {
  const params = useParams();
  const runId = typeof params.runId === "string" ? params.runId : "demo";

  const [run, setRun] = useState<EvaluationRunDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getEvaluationRunDetail(runId)
      .then((data: EvaluationRunDetail) => {
        setRun(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        console.warn("Using demo run details:", err);
        setRun({
          id: runId,
          system_arm: "P2",
          seed: 42,
          status: "COMPLETED",
          git_commit: "9f8a12c",
          manifest_hash: "hash-frozen-v1-manifest-p2-run",
          created_at: new Date().toISOString(),
          metrics: [
            { metric_name: "clean_task_success_rate", value: 0.996 },
            { metric_name: "barge_in_correction_success_rate", value: 1.0 },
            { metric_name: "unsupported_confirmation_rate", value: 0.0 },
            { metric_name: "stale_spoken_confirmation_rate", value: 0.0 },
            { metric_name: "p95_playback_authorization_latency_ms", value: 42.0 },
          ],
        });
        setLoading(false);
      });
  }, [runId]);

  if (loading) {
    return <div style={{ color: "#6B7280", padding: "20px" }}>Loading run details...</div>;
  }

  if (!run) {
    return <div style={{ color: "#DC2626", padding: "20px" }}>Run not found.</div>;
  }

  return (
    <div style={{ maxWidth: "900px", margin: "0 auto" }}>
      <div style={{ marginBottom: "20px" }}>
        <Link
          href="/evaluation"
          style={{ fontSize: "13px", color: "#5D5FEF", textDecoration: "none", fontWeight: 600 }}
        >
          ← Back to Evaluation Overview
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
            S15 • RUN DETAIL &amp; MANIFEST
          </span>
          <span className="font-mono" style={{ fontSize: "12px", color: "#6B7280" }}>
            ID: {run.id}
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: "8px 0 0 0" }}>
          Evaluation Run: Arm {run.system_arm} (Seed {run.seed})
        </h1>
      </div>

      {/* Manifest Card */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "20px",
          marginBottom: "20px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827" }}>
            Frozen Manifest Hashes
          </div>
          <StatusChip label={run.status} variant="emerald" />
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "13px" }}>
          <div>
            <span style={{ color: "#6B7280" }}>Manifest Hash: </span>
            <code className="font-mono" style={{ backgroundColor: "#F3F4F6", padding: "2px 6px", borderRadius: "4px" }}>
              {run.manifest_hash}
            </code>
          </div>
          <div>
            <span style={{ color: "#6B7280" }}>Git Commit: </span>
            <span className="font-mono">{run.git_commit}</span>
          </div>
          <div>
            <span style={{ color: "#6B7280" }}>Deterministic Seed: </span>
            <span className="font-mono">{run.seed}</span>
          </div>
        </div>
      </div>

      {/* Recorded Metrics */}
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
          Evaluated Metrics
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {run.metrics.map((m: { metric_name: string; value: number }) => (
            <div
              key={m.metric_name}
              style={{
                display: "flex",
                justifyContent: "space-between",
                padding: "10px 14px",
                borderRadius: "6px",
                border: "1px solid #E5E7EB",
                backgroundColor: "#F9FAFB",
              }}
            >
              <span className="font-mono" style={{ fontSize: "13px", fontWeight: 600 }}>
                {m.metric_name}
              </span>
              <span
                className="font-mono"
                style={{
                  fontSize: "14px",
                  fontWeight: 700,
                  color: m.value === 0 && m.metric_name.includes("unsupported") ? "#059669" : "#111827",
                }}
              >
                {m.value}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
