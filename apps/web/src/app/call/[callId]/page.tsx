"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "../../../lib/api-client";
import { StatusChip } from "../../../components/StatusChip";
import { RepairAlert } from "../../../components/RepairAlert";
import { RevisionBadge } from "../../../components/RevisionBadge";
import type {
  ConversationPhase,
  ExecutionLifecycle,
  EffectKnowledge,
  ProcessingPhase,
  CoordinationDisposition,
} from "../../../lib/types";

interface TranscriptMessage {
  id: string;
  speaker: "RESIDENT" | "MIRA";
  text: string;
  timestamp: string;
  isDecisiveOutcome?: boolean;
}

export default function LiveCallPage() {
  const params = useParams();
  const router = useRouter();
  const callId = typeof params.callId === "string" ? params.callId : "demo";

  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [isMuted, setIsMuted] = useState(false);
  const [isSpeakerOn, setIsSpeakerOn] = useState(true);

  // Conversation Phase vs 4 Orthogonal Operation Dimensions
  const [conversationPhase, setConversationPhase] = useState<ConversationPhase>("LISTENING");
  const [currentRevision, setCurrentRevision] = useState(1);
  const [executionLifecycle, setExecutionLifecycle] = useState<ExecutionLifecycle>("PREPARED");
  const [effectKnowledge, setEffectKnowledge] = useState<EffectKnowledge>("UNKNOWN");
  const [processingPhase, setProcessingPhase] = useState<ProcessingPhase>("DISPATCHING");
  const [coordinationDisposition, setCoordinationDisposition] =
    useState<CoordinationDisposition>("NORMAL_FLOW");

  const [repairCount, setRepairCount] = useState(0);
  const [safeCaption, setSafeCaption] = useState("Checking technician availability for Tuesday afternoon...");

  const [transcript, setTranscript] = useState<TranscriptMessage[]>([
    {
      id: "m-1",
      speaker: "MIRA",
      text: "Hello! This is MIRA residential maintenance. How can I help you today?",
      timestamp: "00:02",
    },
    {
      id: "m-2",
      speaker: "RESIDENT",
      text: "Hi, I have a leaking kitchen sink and I want to book a plumber for 3 PM tomorrow.",
      timestamp: "00:08",
    },
  ]);

  // Elapsed timer
  useEffect(() => {
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  // Live WebSocket Timeline Connection (M-02)
  useEffect(() => {
    if (!callId || callId === "demo") return;

    const wsUrl = (
      process.env.NEXT_PUBLIC_WS_URL ||
      (typeof window !== "undefined"
        ? window.location.origin.replace(/^http/, "ws")
        : "ws://localhost:8000")
    ) + `/v1/calls/${callId}/timeline`;

    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.event_type === "TIMELINE_SNAPSHOT" || msg.event_type === "WORKFLOW_EVENT") {
            const payload = msg.payload || {};
            if (payload.intent_revision !== undefined) {
              setCurrentRevision(payload.intent_revision);
            }
            if (payload.execution_lifecycle) {
              setExecutionLifecycle(payload.execution_lifecycle);
            }
            if (payload.effect_knowledge) {
              setEffectKnowledge(payload.effect_knowledge);
            }
            if (payload.processing_phase) {
              setProcessingPhase(payload.processing_phase);
            }
            if (payload.coordination_disposition) {
              setCoordinationDisposition(payload.coordination_disposition);
            }
            if (payload.transcript_text) {
              setTranscript((prev) => [
                ...prev,
                {
                  id: `evt-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                  speaker: payload.speaker || "MIRA",
                  text: payload.transcript_text,
                  timestamp: formatElapsed(elapsedSeconds),
                  isDecisiveOutcome: payload.is_decisive || false,
                },
              ]);
            }
          }
        } catch {
          // ignore malformed ws message
        }
      };

      ws.onerror = () => {
        // ws closed or unavailable in test environment
      };
    } catch {
      // WS unsupported in SSR
    }

    return () => {
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close();
      }
    };
  }, [callId, elapsedSeconds]);

  const formatElapsed = (sec: number) => {
    const m = Math.floor(sec / 60)
      .toString()
      .padStart(2, "0");
    const s = (sec % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
  };

  // Simulate or Trigger Mid-Flight Intent Revision (e.g., 3 PM -> 4 PM)
  const handleSimulateCorrection = async () => {
    setConversationPhase("INTERPRETING");
    setSafeCaption("Resident interrupted with revised schedule. Holding confirmation audio...");

    // Record client playback interruption with valid canonical contract (C-02)
    try {
      await api.postPlaybackEvent(callId, {
        event_id: `evt-${Date.now()}`,
        audio_segment_id: "00000000-0000-0000-0000-000000000001",
        event_type: "INTERRUPTED",
        played_ms: 1200,
        frame_index: 240,
        word_index: 4,
      });
    } catch (err) {
      console.warn("Playback telemetry event posted with warning or in mock mode:", err);
    }

    setTranscript((prev) => [
      ...prev,
      {
        id: `m-${Date.now()}-1`,
        speaker: "RESIDENT",
        text: "Actually wait, make that 4 PM instead! 3 PM is too early.",
        timestamp: formatElapsed(elapsedSeconds),
      },
    ]);

    setTimeout(() => {
      setCurrentRevision(2);
      setExecutionLifecycle("DISPATCH_RECORDED");
      setEffectKnowledge("UNKNOWN");
      setProcessingPhase("RECONCILING");
      setCoordinationDisposition("NORMAL_FLOW");
      setRepairCount(1);
      setConversationPhase("SPEAKING_PROGRESS");
      setSafeCaption("Checking 4 PM slot with contractor while inspecting previous dispatch...");

      setTranscript((prev) => [
        ...prev,
        {
          id: `m-${Date.now()}-2`,
          speaker: "MIRA",
          text: "Understood, checking 4 PM for you now. Just a moment while I confirm.",
          timestamp: formatElapsed(elapsedSeconds + 1),
        },
      ]);
    }, 1200);

    setTimeout(() => {
      setExecutionLifecycle("COMMITTED");
      setEffectKnowledge("DEFINITELY_COMMITTED");
      setProcessingPhase("VERIFYING");
      setCoordinationDisposition("NORMAL_FLOW");
      setConversationPhase("SPEAKING_OUTCOME");
      setSafeCaption("Receipt satisfied for revision 2. Spoken confirmation authorized.");

      setTranscript((prev) => [
        ...prev,
        {
          id: `m-${Date.now()}-3`,
          speaker: "MIRA",
          text: "You are confirmed for tomorrow at 4:00 PM for the plumbing repair.",
          timestamp: formatElapsed(elapsedSeconds + 3),
          isDecisiveOutcome: true,
        },
      ]);
      setProcessingPhase("DONE");
      setConversationPhase("LISTENING");
    }, 3200);
  };

  const handleEndCall = () => {
    router.push(`/call/${callId}/summary`);
  };

  return (
    <div style={{ maxWidth: "1000px", margin: "0 auto" }}>
      {/* Header & Session Bar */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "16px 24px",
          marginBottom: "20px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
          <div
            style={{
              width: "12px",
              height: "12px",
              borderRadius: "50%",
              backgroundColor: "#10B981",
              boxShadow: "0 0 0 4px rgba(16, 185, 129, 0.2)",
            }}
          />
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span style={{ fontWeight: 700, fontSize: "16px", color: "#111827" }}>
                Active Call Session
              </span>
              <span
                style={{
                  fontFamily: "JetBrains Mono, monospace",
                  fontSize: "12px",
                  color: "#6B7280",
                }}
              >
                {callId.slice(0, 18)}...
              </span>
            </div>
            <div style={{ fontSize: "12px", color: "#4B5563", marginTop: "2px" }}>
              LiveKit Room: <span className="font-mono">mira-active</span> • Duration:{" "}
              <strong>{formatElapsed(elapsedSeconds)}</strong>
            </div>
          </div>
        </div>

        {/* Audio Controls */}
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <button
            onClick={() => setIsMuted(!isMuted)}
            style={{
              padding: "8px 14px",
              borderRadius: "6px",
              border: "1px solid #D1D5DB",
              backgroundColor: isMuted ? "#FEE2E2" : "#FFFFFF",
              color: isMuted ? "#DC2626" : "#374151",
              fontSize: "13px",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {isMuted ? "🔇 Unmute Mic" : "🎙️ Mute Mic"}
          </button>
          <button
            onClick={() => setIsSpeakerOn(!isSpeakerOn)}
            style={{
              padding: "8px 14px",
              borderRadius: "6px",
              border: "1px solid #D1D5DB",
              backgroundColor: isSpeakerOn ? "#EEF2FF" : "#FFFFFF",
              color: isSpeakerOn ? "#4F46E5" : "#374151",
              fontSize: "13px",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {isSpeakerOn ? "🔊 Speaker On" : "🔈 Speaker Off"}
          </button>
          <button
            onClick={handleEndCall}
            style={{
              padding: "8px 18px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "#DC2626",
              color: "#FFFFFF",
              fontSize: "13px",
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            End Call
          </button>
        </div>
      </div>

      {/* Repair Obligation Banner if present */}
      {repairCount > 0 && (
        <div style={{ marginBottom: "20px" }}>
          <RepairAlert
            count={repairCount}
            description="Stale 3 PM confirmation audio was interrupted. PostgreSQL repair obligation created to guarantee corrective statement."
          />
        </div>
      )}

      {/* Main Grid: Transcript on left, Orthogonal Operation Drawer on right */}
      <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: "20px" }}>
        {/* Left: Transcript & Captions */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            display: "flex",
            flexDirection: "column",
            height: "560px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              borderBottom: "1px solid #E5E7EB",
              paddingBottom: "12px",
              marginBottom: "16px",
            }}
          >
            <span style={{ fontWeight: 700, fontSize: "14px", color: "#111827" }}>
              Live Transcript & Speech Playout
            </span>
            <span style={{ fontSize: "12px", color: "#6B7280" }}>
              Deterministic Speech Gate Active
            </span>
          </div>

          {/* Transcript Scroll Area */}
          <div
            style={{
              flex: 1,
              overflowY: "auto",
              display: "flex",
              flexDirection: "column",
              gap: "14px",
              paddingRight: "8px",
            }}
          >
            {transcript.map((msg) => (
              <div
                key={msg.id}
                style={{
                  alignSelf: msg.speaker === "RESIDENT" ? "flex-end" : "flex-start",
                  maxWidth: "85%",
                }}
              >
                <div
                  style={{
                    fontSize: "11px",
                    fontWeight: 700,
                    color: msg.speaker === "RESIDENT" ? "#4F46E5" : "#059669",
                    marginBottom: "3px",
                    textAlign: msg.speaker === "RESIDENT" ? "right" : "left",
                  }}
                >
                  {msg.speaker} • {msg.timestamp}
                </div>
                <div
                  style={{
                    padding: "10px 14px",
                    borderRadius: "8px",
                    fontSize: "14px",
                    lineHeight: 1.5,
                    backgroundColor: msg.speaker === "RESIDENT" ? "#EEF2FF" : "#F0FDF4",
                    color: "#111827",
                    border: msg.isDecisiveOutcome
                      ? "2px solid #10B981"
                      : `1px solid ${msg.speaker === "RESIDENT" ? "#C7D2FE" : "#BBF7D0"}`,
                  }}
                >
                  {msg.text}
                  {msg.isDecisiveOutcome && (
                    <div
                      style={{
                        marginTop: "6px",
                        fontSize: "10px",
                        fontWeight: 700,
                        color: "#065F46",
                        fontFamily: "JetBrains Mono, monospace",
                      }}
                    >
                      [SATISFIED CLAIM PERMIT CONSUMED]
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Safe Progress Caption */}
          <div
            style={{
              marginTop: "16px",
              padding: "10px 14px",
              backgroundColor: "#F9FAFB",
              border: "1px solid #E5E7EB",
              borderRadius: "6px",
              fontSize: "12px",
              color: "#4B5563",
            }}
          >
            <strong>Safe Progress Caption:</strong> {safeCaption}
          </div>

          {/* Interactive Mid-Call Correction Simulator */}
          <div style={{ marginTop: "12px", display: "flex", gap: "10px" }}>
            <button
              onClick={handleSimulateCorrection}
              style={{
                flex: 1,
                padding: "10px",
                borderRadius: "6px",
                border: "1px solid #5D5FEF",
                backgroundColor: "#F5F3FF",
                color: "#5D5FEF",
                fontWeight: 600,
                fontSize: "13px",
                cursor: "pointer",
              }}
            >
              Simulate Mid-Flight Reschedule (3 PM → 4 PM Barge-in)
            </button>
            <Link
              href={`/calls/${callId}/trace`}
              style={{
                padding: "10px 16px",
                borderRadius: "6px",
                border: "1px solid #D1D5DB",
                backgroundColor: "#FFFFFF",
                color: "#374151",
                textDecoration: "none",
                fontSize: "13px",
                fontWeight: 600,
                display: "inline-flex",
                alignItems: "center",
              }}
            >
              Trace Timeline →
            </Link>
          </div>
        </div>

        {/* Right: S02 Compact State Drawer (Rule 01: 4 Orthogonal Dimensions) */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            display: "flex",
            flexDirection: "column",
            gap: "18px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div>
            <div
              style={{
                fontSize: "11px",
                fontWeight: 700,
                color: "#9CA3AF",
                textTransform: "uppercase",
                letterSpacing: "0.05em",
                marginBottom: "6px",
              }}
            >
              Conversation Phase
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <StatusChip label={conversationPhase} variant="violet" icon="💬" />
              <RevisionBadge revision={currentRevision} />
            </div>
          </div>

          <div style={{ borderTop: "1px solid #E5E7EB", paddingTop: "14px" }}>
            <div
              style={{
                fontSize: "13px",
                fontWeight: 700,
                color: "#111827",
                marginBottom: "12px",
              }}
            >
              Orthogonal Operation Dimensions
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {/* Dim 1: Execution Lifecycle */}
              <div
                style={{
                  padding: "10px",
                  backgroundColor: "#F9FAFB",
                  borderRadius: "6px",
                  border: "1px solid #E5E7EB",
                }}
              >
                <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>
                  1. Execution Lifecycle
                </div>
                <div style={{ marginTop: "4px" }}>
                  <StatusChip
                    label={executionLifecycle}
                    variant={executionLifecycle === "COMMITTED" ? "emerald" : "amber"}
                  />
                </div>
              </div>

              {/* Dim 2: Effect Knowledge */}
              <div
                style={{
                  padding: "10px",
                  backgroundColor: "#F9FAFB",
                  borderRadius: "6px",
                  border: "1px solid #E5E7EB",
                }}
              >
                <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>
                  2. Effect Knowledge (Truth)
                </div>
                <div style={{ marginTop: "4px" }}>
                  <StatusChip
                    label={effectKnowledge}
                    variant={
                      effectKnowledge === "DEFINITELY_COMMITTED"
                        ? "emerald"
                        : effectKnowledge === "UNKNOWN"
                        ? "amber"
                        : "red"
                    }
                  />
                </div>
              </div>

              {/* Dim 3: Processing Phase */}
              <div
                style={{
                  padding: "10px",
                  backgroundColor: "#F9FAFB",
                  borderRadius: "6px",
                  border: "1px solid #E5E7EB",
                }}
              >
                <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>
                  3. Processing Phase
                </div>
                <div style={{ marginTop: "4px" }}>
                  <StatusChip
                    label={processingPhase}
                    variant={processingPhase === "DONE" ? "emerald" : "violet"}
                  />
                </div>
              </div>

              {/* Dim 4: Coordination Disposition */}
              <div
                style={{
                  padding: "10px",
                  backgroundColor: "#F9FAFB",
                  borderRadius: "6px",
                  border: "1px solid #E5E7EB",
                }}
              >
                <div style={{ fontSize: "11px", color: "#6B7280", fontWeight: 600 }}>
                  4. Coordination Disposition
                </div>
                <div style={{ marginTop: "4px" }}>
                  <StatusChip
                    label={coordinationDisposition}
                    variant={coordinationDisposition === "NORMAL_FLOW" ? "emerald" : "amber"}
                  />
                </div>
              </div>
            </div>
          </div>

          <div
            style={{
              marginTop: "auto",
              padding: "12px",
              backgroundColor: "#EFF6FF",
              borderRadius: "6px",
              border: "1px solid #BFDBFE",
              fontSize: "11px",
              color: "#1E40AF",
              lineHeight: 1.4,
            }}
          >
            <strong>Safety Invariant:</strong> No linear &quot;Plan Complete&quot; overclaim. Speech playout is
            strictly gated by PostgreSQL ClaimPermit validation.
          </div>
        </div>
      </div>
    </div>
  );
}
