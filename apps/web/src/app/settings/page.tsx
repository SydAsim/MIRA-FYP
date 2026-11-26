"use client";

import React from "react";

export default function SystemSettingsPage() {
  return (
    <div style={{ maxWidth: "900px", margin: "0 auto" }}>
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
            S17 • SYSTEM &amp; THRESHOLDS
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          System Settings &amp; Engine Hashes
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Read-only system build hashes, voice cascade thresholds, and speech policy versions. Zero secrets or API keys displayed.
        </p>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
        {/* Technology Baseline */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
            Pinned Technology Baseline
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "10px",
              fontFamily: "JetBrains Mono, monospace",
              fontSize: "12px",
            }}
          >
            <div style={{ padding: "8px", backgroundColor: "#F9FAFB", borderRadius: "4px" }}>
              Next.js: <strong>16.3.5 (React 19)</strong>
            </div>
            <div style={{ padding: "8px", backgroundColor: "#F9FAFB", borderRadius: "4px" }}>
              PostgreSQL: <strong>16.9 (Standard)</strong>
            </div>
            <div style={{ padding: "8px", backgroundColor: "#F9FAFB", borderRadius: "4px" }}>
              LiveKit SDK: <strong>2.22.3 (Browser)</strong>
            </div>
            <div style={{ padding: "8px", backgroundColor: "#F9FAFB", borderRadius: "4px" }}>
              FastAPI: <strong>0.141.1 (Python 3.12)</strong>
            </div>
          </div>
        </div>

        {/* Voice Pipeline Thresholds */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
            Voice Pipeline &amp; VAD Thresholds
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "13px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid #F3F4F6", paddingBottom: "6px" }}>
              <span style={{ color: "#4B5563" }}>VAD Silence Endpointing Window:</span>
              <span className="font-mono">450 ms</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid #F3F4F6", paddingBottom: "6px" }}>
              <span style={{ color: "#4B5563" }}>Barge-In Speech Detection Threshold:</span>
              <span className="font-mono">120 ms continuous audio</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid #F3F4F6", paddingBottom: "6px" }}>
              <span style={{ color: "#4B5563" }}>Speech Policy Engine:</span>
              <span className="font-mono">packages/speech_policy (Deterministic Templates)</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", paddingBottom: "6px" }}>
              <span style={{ color: "#4B5563" }}>Default Timezone:</span>
              <span className="font-mono">Asia/Karachi (UTC Database Stored)</span>
            </div>
          </div>
        </div>

        {/* Database Integrity Notice */}
        <div
          style={{
            backgroundColor: "#F0FDF4",
            border: "1px solid #BBF7D0",
            borderRadius: "8px",
            padding: "16px",
            fontSize: "13px",
            color: "#065F46",
          }}
        >
          <strong>PostgreSQL Constitution:</strong> Database engine operates strictly on PostgreSQL 16 with GiST
          exclusion constraints and SKIP LOCKED worker leasing. Zero lock-in to Supabase or third-party proprietary backends.
        </div>
      </div>
    </div>
  );
}
