import React from "react";

interface EnvironmentBannerProps {
  experimentMode?: boolean;
  degradedState?: boolean;
}

export const EnvironmentBanner: React.FC<EnvironmentBannerProps> = ({
  experimentMode = false,
  degradedState = false,
}) => {
  if (experimentMode) {
    return (
      <div
        role="status"
        style={{
          backgroundColor: "#DC2626",
          color: "#FFFFFF",
          padding: "6px 20px",
          fontSize: "12px",
          fontWeight: 700,
          textAlign: "center",
          letterSpacing: "0.05em",
        }}
      >
        RESEARCH MODE ACTIVE — Barrier timing & fault injection enabled. Synthetic residential domain.
      </div>
    );
  }

  if (degradedState) {
    return (
      <div
        role="status"
        style={{
          backgroundColor: "#D97706",
          color: "#FFFFFF",
          padding: "6px 20px",
          fontSize: "12px",
          fontWeight: 700,
          textAlign: "center",
          letterSpacing: "0.05em",
        }}
      >
        SYSTEM DEGRADED — Provider or Verifier currently reconciling. Authoritative receipts required.
      </div>
    );
  }

  return null;
};
