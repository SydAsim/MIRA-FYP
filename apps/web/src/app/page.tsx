"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../lib/api-client";
import type { PublicConfig } from "../lib/types";

export default function LandingPage() {
  const router = useRouter();
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [hasConsent, setHasConsent] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPublicConfig()
      .then(setConfig)
      .catch((err) => {
        console.warn("Using offline fallback config:", err);
        setConfig({
          system_name: "MIRA — Commit-Aware Voice Agent",
          domain: "Synthetic Residential Maintenance",
          database: "PostgreSQL 16",
          experiment_mode: false,
          default_timezone: "Asia/Karachi",
          seeds: {
            default_actor_id: "00000000-0000-0000-0000-000000000001",
            default_resident_id: "00000000-0000-0000-0000-000000000002",
            default_property_id: null,
          },
        });
      });
  }, []);

  const handleStartConversation = async () => {
    if (!hasConsent || isStarting || !config) return;
    setIsStarting(true);
    setError(null);

    try {
      const actorId = config.seeds.default_actor_id || "00000000-0000-0000-0000-000000000001";
      const residentId = config.seeds.default_resident_id || "00000000-0000-0000-0000-000000000002";
      const propertyId = config.seeds.default_property_id || "00000000-0000-0000-0000-000000000003";

      const res = await api.createCall({
        actor_id: actorId,
        resident_id: residentId,
        property_id: propertyId,
        livekit_room: `mira-session-${Date.now()}`,
      });

      router.push(`/call/${res.call_id}`);
    } catch (err: unknown) {
      console.error("Failed to start call session:", err);
      setError(err instanceof Error ? err.message : "Failed to initiate call session");
      setIsStarting(false);
    }
  };

  return (
    <div style={{ maxWidth: "760px", margin: "40px auto" }}>
      <div
        style={{
          backgroundColor: "#FFFFFF",
          borderRadius: "12px",
          border: "1px solid #E5E7EB",
          padding: "36px",
          boxShadow: "0 4px 6px -1px rgba(0, 0, 0, 0.05)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}>
          <span
            style={{
              padding: "4px 10px",
              borderRadius: "6px",
              backgroundColor: "#EEF2FF",
              color: "#5D5FEF",
              fontSize: "12px",
              fontWeight: 700,
              fontFamily: "JetBrains Mono, monospace",
            }}
          >
            S01 • CALLER JOURNEY
          </span>
          <span style={{ fontSize: "12px", color: "#6B7280" }}>
            Synthetic Maintenance Scheduling Instrument
          </span>
        </div>

        <h1 style={{ fontSize: "28px", fontWeight: 800, color: "#111827", margin: "0 0 12px 0" }}>
          MIRA Voice Agent
        </h1>

        <p style={{ fontSize: "15px", color: "#4B5563", lineHeight: 1.6, margin: "0 0 24px 0" }}>
          Experience a commit-aware voice agent engineered to prevent stale spoken confirmations
          and duplicate side effects. If you change your appointment time mid-sentence while an
          external booking is in-flight, MIRA reconciles provider truth before speaking.
        </p>

        {/* Safety & Protocol Guarantees */}
        <div
          style={{
            backgroundColor: "#F9FAFB",
            border: "1px solid #E5E7EB",
            borderRadius: "8px",
            padding: "16px 20px",
            marginBottom: "24px",
          }}
        >
          <div style={{ fontWeight: 700, fontSize: "14px", color: "#111827", marginBottom: "8px" }}>
            Deterministic Protocol Guarantees
          </div>
          <ul style={{ margin: 0, paddingLeft: "20px", fontSize: "13px", color: "#4B5563", lineHeight: 1.6 }}>
            <li>
              <strong>Consequential outcomes are confirmed only after verification:</strong> Spoken
              confirmations strictly require a verified ClaimPermit backed by PostgreSQL.
            </li>
            <li>
              <strong>Zero unverified assumptions:</strong> Timeouts or dropped responses transition to
              UNKNOWN and trigger background reconciliation rather than false failure.
            </li>
            <li>
              <strong>Durable Repair:</strong> Any stale speech played before an interruption is
              tracked as an active Repair Obligation in PostgreSQL.
            </li>
          </ul>
        </div>

        {/* Synthetic Prototype Notice */}
        <div
          style={{
            backgroundColor: "#EFF6FF",
            border: "1px solid #BFDBFE",
            borderRadius: "8px",
            padding: "12px 16px",
            marginBottom: "24px",
            fontSize: "13px",
            color: "#1E40AF",
          }}
        >
          <strong>Synthetic Prototype:</strong> Operates strictly in the synthetic residential
          maintenance domain (Timezone: {config?.default_timezone || "Asia/Karachi"}). All resident
          identities and maintenance work orders are simulated fixtures.
        </div>

        {/* Consent Checkbox */}
        <label
          style={{
            display: "flex",
            alignItems: "flex-start",
            gap: "12px",
            padding: "14px",
            backgroundColor: hasConsent ? "#F5F3FF" : "#FFFFFF",
            border: `1px solid ${hasConsent ? "#DDD6FE" : "#D1D5DB"}`,
            borderRadius: "8px",
            cursor: "pointer",
            marginBottom: "24px",
            transition: "all 0.15s ease",
          }}
        >
          <input
            type="checkbox"
            checked={hasConsent}
            onChange={(e) => setHasConsent(e.target.checked)}
            style={{ marginTop: "3px", width: "16px", height: "16px", cursor: "pointer" }}
            id="consent-checkbox"
          />
          <div style={{ fontSize: "13px", color: "#374151", lineHeight: 1.4 }}>
            <span style={{ fontWeight: 600 }}>I consent to voice audio recording and synthetic transcript analysis</span>
            <div style={{ color: "#6B7280", marginTop: "2px" }}>
              Audio frames are streamed to the local voice worker. Playback exposure is measured for verification safety.
            </div>
          </div>
        </label>

        {error && (
          <div
            style={{
              padding: "12px 16px",
              backgroundColor: "#FEF2F2",
              border: "1px solid #FECACA",
              borderRadius: "6px",
              color: "#991B1B",
              fontSize: "13px",
              marginBottom: "20px",
            }}
          >
            {error}
          </div>
        )}

        {/* Action Button */}
        <button
          onClick={handleStartConversation}
          disabled={!hasConsent || isStarting}
          style={{
            width: "100%",
            padding: "14px",
            borderRadius: "8px",
            backgroundColor: hasConsent && !isStarting ? "#5D5FEF" : "#9CA3AF",
            color: "#FFFFFF",
            fontSize: "16px",
            fontWeight: 700,
            border: "none",
            cursor: hasConsent && !isStarting ? "pointer" : "not-allowed",
            boxShadow: hasConsent && !isStarting ? "0 4px 6px -1px rgba(93, 95, 239, 0.3)" : "none",
            transition: "all 0.2s ease",
          }}
        >
          {isStarting ? "Initializing Session & LiveKit Room..." : "Start Conversation"}
        </button>
      </div>
    </div>
  );
}
