"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../../../lib/api-client";

export default function ExperimentLauncherPage() {
  const router = useRouter();
  const [systemArm, setSystemArm] = useState("P2");
  const [seed, setSeed] = useState(42);
  const [barrier, setBarrier] = useState("P5");
  const [faultSchedule, setFaultSchedule] = useState("DROP_RESPONSE");
  const [repetitions, setRepetitions] = useState(10);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isLaunching, setIsLaunching] = useState(false);

  const totalRuns = repetitions;

  const handleConfirmLaunch = async () => {
    setIsLaunching(true);
    try {
      const run = await api.createEvaluationRun({
        system_arm: systemArm,
        seed,
        manifest_hash: `manifest-barrier-${barrier}-${faultSchedule}`,
      });
      setIsModalOpen(false);
      router.push(`/evaluation/runs/${run.id}`);
    } catch {
      setIsModalOpen(false);
      router.push("/evaluation");
    } finally {
      setIsLaunching(false);
    }
  };

  return (
    <div style={{ maxWidth: "800px", margin: "0 auto" }}>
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
            S16 • EXPERIMENT LAUNCHER
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          Launch Research Evaluation Run
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Configure system arms, P0–P9 synchronization barriers, and deterministic fault injectors. Production credentials blocked.
        </p>
      </div>

      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "24px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {/* System Arm */}
          <div>
            <label style={{ fontSize: "13px", fontWeight: 600, color: "#374151" }}>System Arm</label>
            <select
              value={systemArm}
              onChange={(e) => setSystemArm(e.target.value)}
              style={{
                width: "100%",
                padding: "10px",
                borderRadius: "6px",
                border: "1px solid #D1D5DB",
                marginTop: "4px",
                fontSize: "13px",
              }}
            >
              <option value="B0">B0 — Naive Single-Prompt</option>
              <option value="B1">B1 — Tool-Gated Linear</option>
              <option value="B2">B2 — Two-Phase Lock</option>
              <option value="B3">B3 — Speculative Playout</option>
              <option value="P1">P1 — Commit-Aware Core</option>
              <option value="P2">P2 — Full Protocol + Durable Repair (Recommended)</option>
            </select>
          </div>

          {/* Barrier */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "12px" }}>
            <div>
              <label style={{ fontSize: "13px", fontWeight: 600, color: "#374151" }}>
                Named Synchronization Barrier
              </label>
              <select
                value={barrier}
                onChange={(e) => setBarrier(e.target.value)}
                style={{
                  width: "100%",
                  padding: "10px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                }}
              >
                <option value="P0">P0 — Initial Dial / Greeting</option>
                <option value="P1">P1 — Slot Proposed</option>
                <option value="P2">P2 — Dispatch In-Flight</option>
                <option value="P3">P3 — Mid-Flight Interruption Injected</option>
                <option value="P4">P4 — Stale Confirmation Queued</option>
                <option value="P5">P5 — Stale Confirmation Partly Played</option>
                <option value="P6">P6 — Provider Reconciled</option>
                <option value="P7">P7 — Compensation Executed</option>
                <option value="P8">P8 — Repaired Outcome Spoken</option>
                <option value="P9">P9 — Session Teardown</option>
              </select>
            </div>

            <div>
              <label style={{ fontSize: "13px", fontWeight: 600, color: "#374151" }}>
                Deterministic Fault Injector
              </label>
              <select
                value={faultSchedule}
                onChange={(e) => setFaultSchedule(e.target.value)}
                style={{
                  width: "100%",
                  padding: "10px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                }}
              >
                <option value="NONE">NONE (Clean Flow)</option>
                <option value="DROP_RESPONSE">DROP_RESPONSE (Hidden Commit)</option>
                <option value="DELAY_RESPONSE">DELAY_RESPONSE (Timeout Induced)</option>
                <option value="DUPLICATE_REQUEST">DUPLICATE_REQUEST (Idempotency Stress)</option>
                <option value="HTTP_5XX">HTTP_5XX (Transient Downstream Failure)</option>
                <option value="PROCESS_CRASH">PROCESS_CRASH (Mid-Flight Failover)</option>
                <option value="REDIS_FLUSH">REDIS_FLUSH (Cache Loss Mid-Session)</option>
              </select>
            </div>
          </div>

          {/* Seed & Repetitions */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "12px" }}>
            <div>
              <label style={{ fontSize: "13px", fontWeight: 600, color: "#374151" }}>
                Deterministic Seed
              </label>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                style={{
                  width: "100%",
                  padding: "10px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                  fontFamily: "JetBrains Mono, monospace",
                }}
              />
            </div>
            <div>
              <label style={{ fontSize: "13px", fontWeight: 600, color: "#374151" }}>
                Repetition Count (Denominator)
              </label>
              <input
                type="number"
                value={repetitions}
                onChange={(e) => setRepetitions(Number(e.target.value))}
                style={{
                  width: "100%",
                  padding: "10px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                  fontFamily: "JetBrains Mono, monospace",
                }}
              />
            </div>
          </div>

          <button
            onClick={() => setIsModalOpen(true)}
            style={{
              marginTop: "8px",
              padding: "12px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "#5D5FEF",
              color: "#FFFFFF",
              fontSize: "14px",
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            Review &amp; Launch Experiment ({totalRuns} Iterations)
          </button>
        </div>
      </div>

      {/* Confirmation Modal */}
      {isModalOpen && (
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
            style={{
              backgroundColor: "#FFFFFF",
              borderRadius: "8px",
              padding: "24px",
              maxWidth: "460px",
              width: "100%",
              boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.1)",
            }}
          >
            <h3 style={{ margin: "0 0 12px 0", fontSize: "18px", fontWeight: 700 }}>
              Confirm Experiment Execution
            </h3>
            <p style={{ fontSize: "14px", color: "#4B5563", lineHeight: 1.5 }}>
              You are about to launch <strong>{totalRuns}</strong> automated test iterations using system
              arm <strong>{systemArm}</strong>, barrier <strong>{barrier}</strong>, and fault schedule{" "}
              <strong>{faultSchedule}</strong>.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px", marginTop: "20px" }}>
              <button
                onClick={() => setIsModalOpen(false)}
                style={{
                  padding: "8px 16px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  backgroundColor: "#FFFFFF",
                  fontSize: "13px",
                  cursor: "pointer",
                }}
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmLaunch}
                disabled={isLaunching}
                style={{
                  padding: "8px 18px",
                  borderRadius: "6px",
                  border: "none",
                  backgroundColor: "#5D5FEF",
                  color: "#FFFFFF",
                  fontSize: "13px",
                  fontWeight: 600,
                  cursor: isLaunching ? "not-allowed" : "pointer",
                }}
              >
                {isLaunching ? "Launching..." : "Confirm & Run"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
