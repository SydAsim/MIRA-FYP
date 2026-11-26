import React from "react";
import type { WorkflowEvent } from "../lib/types";
import { RevisionBadge } from "./RevisionBadge";

interface EventTimelineProps {
  events: WorkflowEvent[];
}

export const EventTimeline: React.FC<EventTimelineProps> = ({ events }) => {
  if (events.length === 0) {
    return (
      <div style={{ color: "#6B7280", fontSize: "13px", padding: "16px", textAlign: "center" }}>
        No events recorded for this workflow.
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      {events.map((ev) => {
        let badgeColor = "#E5E7EB";
        if (ev.event_type.includes("COMMIT") || ev.event_type.includes("SATISFIED")) {
          badgeColor = "#A7F3D0";
        } else if (ev.event_type.includes("RECONCIL") || ev.event_type.includes("UNKNOWN")) {
          badgeColor = "#FDE68A";
        } else if (ev.event_type.includes("SUPERSEDED") || ev.event_type.includes("REPAIR")) {
          badgeColor = "#FECACA";
        }

        return (
          <div
            key={ev.id}
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "12px",
              padding: "10px 14px",
              backgroundColor: "#FFFFFF",
              borderRadius: "6px",
              border: `1px solid ${badgeColor}`,
              boxShadow: "0 1px 2px rgba(0,0,0,0.03)",
            }}
          >
            <div
              style={{
                fontFamily: "JetBrains Mono, monospace",
                fontSize: "12px",
                fontWeight: 700,
                color: "#6B7280",
                width: "32px",
              }}
            >
              #{ev.sequence}
            </div>

            <div style={{ flex: 1 }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span
                  style={{
                    fontFamily: "JetBrains Mono, monospace",
                    fontWeight: 700,
                    fontSize: "13px",
                    color: "#111827",
                  }}
                >
                  {ev.event_type}
                </span>

                {ev.intent_revision !== null && (
                  <RevisionBadge revision={ev.intent_revision} />
                )}

                {ev.operation_id && (
                  <span
                    style={{
                      fontFamily: "JetBrains Mono, monospace",
                      fontSize: "11px",
                      color: "#6B7280",
                    }}
                  >
                    op: {ev.operation_id.slice(0, 8)}...
                  </span>
                )}

                <span style={{ fontSize: "11px", color: "#9CA3AF", marginLeft: "auto" }}>
                  {new Date(ev.created_at).toLocaleTimeString()}
                </span>
              </div>

              {Object.keys(ev.payload || {}).length > 0 && (
                <pre
                  style={{
                    margin: "8px 0 0 0",
                    padding: "8px",
                    borderRadius: "4px",
                    backgroundColor: "#F9FAFB",
                    fontFamily: "JetBrains Mono, monospace",
                    fontSize: "11px",
                    color: "#374151",
                    overflowX: "auto",
                  }}
                >
                  {JSON.stringify(ev.payload, null, 2)}
                </pre>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
};
