import React from "react";

interface RevisionBadgeProps {
  revision: number;
  isCurrent?: boolean;
}

export const RevisionBadge: React.FC<RevisionBadgeProps> = ({ revision, isCurrent = true }) => {
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        padding: "2px 8px",
        borderRadius: "4px",
        fontSize: "12px",
        fontFamily: "JetBrains Mono, monospace",
        fontWeight: 700,
        backgroundColor: isCurrent ? "#F5F3FF" : "#F3F4F6",
        color: isCurrent ? "#5B21B6" : "#6B7280",
        border: `1px solid ${isCurrent ? "#DDD6FE" : "#E5E7EB"}`,
      }}
    >
      rev {revision}
    </span>
  );
};
