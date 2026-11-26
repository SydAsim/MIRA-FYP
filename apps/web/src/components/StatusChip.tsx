import React from "react";

export type StatusVariant = "emerald" | "amber" | "red" | "violet" | "gray";

interface StatusChipProps {
  label: string;
  variant: StatusVariant;
  icon?: string;
  tooltip?: string;
}

const variantStyles: Record<StatusVariant, { bg: string; text: string; border: string; dot: string }> = {
  emerald: { bg: "#ECFDF5", text: "#065F46", border: "#A7F3D0", dot: "#10B981" },
  amber: { bg: "#FFFBEB", text: "#92400E", border: "#FDE68A", dot: "#F59E0B" },
  red: { bg: "#FEF2F2", text: "#991B1B", border: "#FECACA", dot: "#EF4444" },
  violet: { bg: "#F5F3FF", text: "#5B21B6", border: "#DDD6FE", dot: "#8B5CF6" },
  gray: { bg: "#F3F4F6", text: "#374151", border: "#E5E7EB", dot: "#9CA3AF" },
};

export const StatusChip: React.FC<StatusChipProps> = ({ label, variant, icon, tooltip }) => {
  const s = variantStyles[variant];
  return (
    <span
      title={tooltip}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "6px",
        padding: "3px 10px",
        borderRadius: "9999px",
        fontSize: "12px",
        fontWeight: 600,
        backgroundColor: s.bg,
        color: s.text,
        border: `1px solid ${s.border}`,
        whiteSpace: "nowrap",
      }}
    >
      <span
        style={{
          width: "6px",
          height: "6px",
          borderRadius: "50%",
          backgroundColor: s.dot,
        }}
      />
      {icon && <span>{icon}</span>}
      <span>{label}</span>
    </span>
  );
};
