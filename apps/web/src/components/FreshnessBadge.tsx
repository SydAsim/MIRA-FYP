import React from "react";

interface FreshnessBadgeProps {
  validFrom: string;
  validUntil: string;
  invalidatedAt?: string | null;
}

export const FreshnessBadge: React.FC<FreshnessBadgeProps> = ({
  validUntil,
  invalidatedAt,
}) => {
  const isInvalidated = Boolean(invalidatedAt);
  const isExpired = new Date(validUntil).getTime() < Date.now();

  if (isInvalidated) {
    return (
      <span
        style={{
          fontSize: "11px",
          padding: "2px 6px",
          borderRadius: "4px",
          backgroundColor: "#FEF2F2",
          color: "#991B1B",
          border: "1px solid #FECACA",
          fontWeight: 600,
        }}
      >
        INVALIDATED
      </span>
    );
  }

  if (isExpired) {
    return (
      <span
        style={{
          fontSize: "11px",
          padding: "2px 6px",
          borderRadius: "4px",
          backgroundColor: "#FFFBEB",
          color: "#92400E",
          border: "1px solid #FDE68A",
          fontWeight: 600,
        }}
      >
        EXPIRED
      </span>
    );
  }

  return (
    <span
      style={{
        fontSize: "11px",
        padding: "2px 6px",
        borderRadius: "4px",
        backgroundColor: "#ECFDF5",
        color: "#065F46",
        border: "1px solid #A7F3D0",
        fontWeight: 600,
      }}
    >
      FRESH
    </span>
  );
};
