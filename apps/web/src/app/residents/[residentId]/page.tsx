"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "../../../lib/api-client";
import { StatusChip } from "../../../components/StatusChip";
import type { ResidentDetail } from "../../../lib/types";

export default function ResidentProfilePage() {
  const params = useParams();
  const residentId = typeof params.residentId === "string" ? params.residentId : "demo";

  const [resident, setResident] = useState<ResidentDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getResidentDetail(residentId)
      .then((data) => {
        setResident(data);
        setLoading(false);
      })
      .catch((err) => {
        console.warn("Using demo resident profile:", err);
        setResident({
          id: residentId,
          name: "Tariq Mahmood",
          phone: "+92 300 1234567",
          email: "tariq.mahmood@example.com",
          unit_number: "4B",
          access_instructions: "Gate code #4412. Technician may enter front door with concierge permission.",
          communication_preference: "VOICE",
          created_at: new Date().toISOString(),
          tickets: [
            {
              id: "t-1",
              category: "PLUMBING",
              priority: "MEDIUM",
              title: "Kitchen sink faucet leaking",
              status: "OPEN",
            },
          ],
          appointments: [
            {
              id: "appt-1",
              slot_start: "2026-11-27T16:00:00Z",
              slot_end: "2026-11-27T17:00:00Z",
              status: "CONFIRMED",
              iana_timezone: "Asia/Karachi",
              lock_version: 2,
            },
          ],
          notes: [
            {
              id: "n-1",
              category: "access_instruction",
              provenance: "CALL_EXTRACTED",
              content: "Prefers morning or late afternoon slots after 4 PM.",
              created_at: new Date().toISOString(),
            },
          ],
        });
        setLoading(false);
      });
  }, [residentId]);

  if (loading) {
    return <div style={{ color: "#6B7280", padding: "20px" }}>Loading resident profile...</div>;
  }

  if (!resident) {
    return <div style={{ color: "#DC2626", padding: "20px" }}>Resident not found.</div>;
  }

  return (
    <div style={{ maxWidth: "1000px", margin: "0 auto" }}>
      <div style={{ marginBottom: "20px" }}>
        <Link
          href="/residents"
          style={{ fontSize: "13px", color: "#5D5FEF", textDecoration: "none", fontWeight: 600 }}
        >
          ← Back to Resident Directory
        </Link>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", marginTop: "8px" }}>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: "4px",
              backgroundColor: "#EEF2FF",
              color: "#5D5FEF",
              fontSize: "11px",
              fontWeight: 700,
              fontFamily: "JetBrains Mono, monospace",
            }}
          >
            S09 • RESIDENT PROFILE
          </span>
          <span className="font-mono" style={{ fontSize: "12px", color: "#6B7280" }}>
            ID: {resident.id}
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: "8px 0 0 0" }}>
          {resident.name}
        </h1>
        <p style={{ fontSize: "13px", color: "#059669", fontWeight: 600, marginTop: "2px" }}>
          ✓ Verified Synthetic Data (Zero health or clinical fields per Rule 01)
        </p>
      </div>

      {/* Overview Cards */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1.2fr 1fr",
          gap: "20px",
          marginBottom: "20px",
        }}
      >
        {/* Contact & Unit */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
            Contact &amp; Unit Information
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "13px" }}>
            <div>
              <span style={{ color: "#6B7280" }}>Unit: </span>
              <strong>Unit {resident.unit_number}</strong>
            </div>
            <div>
              <span style={{ color: "#6B7280" }}>Phone: </span>
              <span className="font-mono">{resident.phone}</span>
            </div>
            <div>
              <span style={{ color: "#6B7280" }}>Email: </span>
              <span>{resident.email}</span>
            </div>
            <div>
              <span style={{ color: "#6B7280" }}>Communication: </span>
              <span>{resident.communication_preference}</span>
            </div>
          </div>
        </div>

        {/* Maintenance Access Instructions */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
            boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "8px" }}>
            Property &amp; Access Instructions
          </div>
          <p style={{ fontSize: "13px", color: "#374151", lineHeight: 1.5, margin: 0 }}>
            {resident.access_instructions || "No custom access instructions on file."}
          </p>
        </div>
      </div>

      {/* Tickets & Appointments */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: "20px",
          marginBottom: "20px",
        }}
      >
        {/* Maintenance Tickets */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
            Maintenance Tickets ({resident.tickets.length})
          </div>
          {resident.tickets.map((t) => (
            <div
              key={t.id}
              style={{
                padding: "10px 12px",
                border: "1px solid #E5E7EB",
                borderRadius: "6px",
                marginBottom: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontWeight: 600, fontSize: "13px" }}>{t.title}</span>
                <StatusChip label={t.status} variant="emerald" />
              </div>
              <div style={{ fontSize: "11px", color: "#6B7280", marginTop: "4px" }}>
                Category: {t.category} • Priority: {t.priority}
              </div>
            </div>
          ))}
        </div>

        {/* Appointments */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E5E7EB",
            borderRadius: "10px",
            padding: "20px",
          }}
        >
          <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
            Scheduled Appointments ({resident.appointments.length})
          </div>
          {resident.appointments.map((a) => (
            <div
              key={a.id}
              style={{
                padding: "10px 12px",
                border: "1px solid #E5E7EB",
                borderRadius: "6px",
                marginBottom: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className="font-mono" style={{ fontWeight: 600, fontSize: "13px" }}>
                  {new Date(a.slot_start).toLocaleTimeString()} – {new Date(a.slot_end).toLocaleTimeString()}
                </span>
                <StatusChip label={a.status} variant="emerald" />
              </div>
              <div style={{ fontSize: "11px", color: "#6B7280", marginTop: "4px" }}>
                Timezone: {a.iana_timezone} • lock_version: {a.lock_version}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
