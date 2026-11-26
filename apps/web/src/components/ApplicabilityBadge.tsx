import React from "react";

interface ApplicabilityBadgeProps {
  workflowRevision: number;
  receiptRevision: number;
}

export const ApplicabilityBadge: React.FC<ApplicabilityBadgeProps> = ({
  workflowRevision,
  receiptRevision,
}) => {
  const isApplicable = workflowRevision === receiptRevision;
  return (
    <span
      style={{
        fontSize: "11px",
        padding: "2px 8px",
        borderRadius: "4px",
        backgroundColor: isApplicable ? "#EFF6FF" : "#FEF3C7",
        color: isApplicable ? "#1E40AF" : "#92400E",
        border: `1px solid ${isApplicable ? "#BFDBFE" : "#FDE68A"}`,
        fontWeight: 600,
      }}
    >
      {isApplicable
        ? `APPLICABLE (rev ${receiptRevision})`
        : `SUPERSEDED (rev ${receiptRevision} vs current ${workflowRevision})`}
    </span>
  );
};
