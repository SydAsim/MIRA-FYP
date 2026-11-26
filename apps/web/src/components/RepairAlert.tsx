import React from "react";

interface RepairAlertProps {
  count?: number;
  description?: string;
}

export const RepairAlert: React.FC<RepairAlertProps> = ({
  count = 1,
  description = "Stale decisive audio was partly or fully played before caller revised intent. Durable repair obligation active in PostgreSQL.",
}) => {
  return (
    <div
      role="alert"
      style={{
        display: "flex",
        alignItems: "flex-start",
        gap: "12px",
        backgroundColor: "#FFFBEB",
        border: "1px solid #F59E0B",
        borderRadius: "8px",
        padding: "12px 16px",
        color: "#92400E",
      }}
    >
      <span style={{ fontSize: "18px" }}>⚠️</span>
      <div style={{ flex: 1 }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span style={{ fontWeight: 700, fontSize: "14px" }}>
            Active Repair Obligation ({count})
          </span>
          <span
            style={{
              fontSize: "11px",
              backgroundColor: "#FDE68A",
              padding: "2px 6px",
              borderRadius: "4px",
              fontWeight: 600,
            }}
          >
            POSTGRES-DURABLE
          </span>
        </div>
        <div style={{ fontSize: "13px", marginTop: "4px", lineHeight: 1.4 }}>
          {description}
        </div>
      </div>
    </div>
  );
};
