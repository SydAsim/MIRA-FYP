"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../../lib/api-client";
import { DataTable, Column } from "../../components/DataTable";
import type { Resident } from "../../lib/types";

export default function ResidentsDirectoryPage() {
  const [residents, setResidents] = useState<Resident[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listResidents()
      .then((data) => {
        setResidents(data);
        setLoading(false);
      })
      .catch((err) => {
        console.warn("Using fallback residents:", err);
        setResidents([
          {
            id: "res-1",
            name: "Tariq Mahmood",
            phone: "+92 300 1234567",
            email: "tariq.mahmood@example.com",
            unit_number: "4B",
            communication_preference: "VOICE",
            created_at: new Date().toISOString(),
          },
          {
            id: "res-2",
            name: "Ayesha Khan",
            phone: "+92 301 7654321",
            email: "ayesha.khan@example.com",
            unit_number: "12A",
            communication_preference: "SMS",
            created_at: new Date().toISOString(),
          },
        ]);
        setLoading(false);
      });
  }, []);

  const columns: Column<Resident>[] = [
    {
      header: "Resident Name",
      accessorKey: "name",
      render: (r) => (
        <div>
          <div style={{ fontWeight: 600 }}>{r.name}</div>
          <div style={{ fontSize: "11px", color: "#6B7280" }}>Synthetic Demo Profile</div>
        </div>
      ),
    },
    {
      header: "Unit Number",
      accessorKey: "unit_number",
      render: (r) => <span className="font-mono" style={{ fontWeight: 600 }}>Unit {r.unit_number}</span>,
    },
    {
      header: "Contact",
      render: (r) => (
        <div style={{ fontSize: "12px" }}>
          <div>{r.phone}</div>
          <div style={{ color: "#6B7280" }}>{r.email}</div>
        </div>
      ),
    },
    {
      header: "Preference",
      accessorKey: "communication_preference",
      render: (r) => (
        <span
          style={{
            padding: "2px 8px",
            borderRadius: "4px",
            backgroundColor: "#F3F4F6",
            fontSize: "11px",
            fontWeight: 600,
          }}
        >
          {r.communication_preference}
        </span>
      ),
    },
    {
      header: "Actions",
      render: (r) => (
        <Link
          href={`/residents/${r.id}`}
          style={{
            fontSize: "12px",
            fontWeight: 600,
            color: "#5D5FEF",
            textDecoration: "none",
          }}
        >
          View Profile →
        </Link>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: "1100px", margin: "0 auto" }}>
      <div style={{ marginBottom: "20px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "4px" }}>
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
            S08 • RESIDENT DIRECTORY
          </span>
          <span style={{ fontSize: "12px", color: "#6B7280" }}>
            Synthetic Maintenance Domain
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          Synthetic Resident Directory
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Residential property management contacts and unit numbers. Strictly zero health or clinical data stored.
        </p>
      </div>

      {loading ? (
        <div style={{ color: "#6B7280", fontSize: "13px" }}>Loading resident directory...</div>
      ) : (
        <DataTable
          columns={columns}
          data={residents}
          keyExtractor={(r) => r.id}
          emptyMessage="No residents found."
        />
      )}
    </div>
  );
}
