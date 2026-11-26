"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";

export const TopBar: React.FC = () => {
  const [searchId, setSearchId] = useState("");
  const router = useRouter();

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = searchId.trim();
    if (!trimmed) return;

    if (trimmed.startsWith("call-") || trimmed.length === 36) {
      router.push(`/calls/${trimmed}/trace`);
    } else if (trimmed.startsWith("appt-")) {
      router.push(`/appointments/${trimmed}`);
    } else if (trimmed.startsWith("res-")) {
      router.push(`/residents/${trimmed}`);
    } else {
      router.push(`/calls/${trimmed}/trace`);
    }
  };

  return (
    <header
      style={{
        height: "60px",
        backgroundColor: "#FFFFFF",
        borderBottom: "1px solid #E5E7EB",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0 24px",
        position: "sticky",
        top: 0,
        zIndex: 10,
      }}
    >
      <form onSubmit={handleSearch} style={{ display: "flex", alignItems: "center", gap: "8px" }}>
        <input
          type="text"
          value={searchId}
          onChange={(e) => setSearchId(e.target.value)}
          placeholder="Global search by UUID (Call, Appt, Resident)..."
          style={{
            width: "360px",
            padding: "8px 12px",
            fontSize: "13px",
            borderRadius: "6px",
            border: "1px solid #D1D5DB",
            backgroundColor: "#F9FAFB",
            fontFamily: "JetBrains Mono, monospace",
          }}
        />
        <button
          type="submit"
          style={{
            padding: "8px 14px",
            borderRadius: "6px",
            backgroundColor: "#5D5FEF",
            color: "#FFFFFF",
            border: "none",
            fontSize: "13px",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Inspect
        </button>
      </form>

      <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "12px", color: "#065F46" }}>
          <span
            style={{
              width: "8px",
              height: "8px",
              borderRadius: "50%",
              backgroundColor: "#10B981",
            }}
          />
          <span>API 8000 Connected</span>
        </div>

        <span
          style={{
            padding: "4px 10px",
            borderRadius: "9999px",
            fontSize: "11px",
            fontWeight: 700,
            backgroundColor: "#F3F4F6",
            color: "#374151",
            border: "1px solid #E5E7EB",
            fontFamily: "JetBrains Mono, monospace",
          }}
        >
          ACTOR: RESIDENT (SYNTHETIC)
        </span>
      </div>
    </header>
  );
};
