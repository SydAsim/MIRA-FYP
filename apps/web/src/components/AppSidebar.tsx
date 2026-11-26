"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

interface NavItem {
  label: string;
  href: string;
  section: "JOURNEY" | "OPERATIONS" | "RESEARCH";
  icon: string;
}

const navItems: NavItem[] = [
  // Caller Journey
  { label: "S01 Landing & Consent", href: "/", section: "JOURNEY", icon: "🎙️" },
  { label: "S02 Live Session", href: "/call/demo", section: "JOURNEY", icon: "🔊" },
  { label: "S03 Call Summary", href: "/call/demo/summary", section: "JOURNEY", icon: "📋" },

  // Operations
  { label: "S04 Dashboard", href: "/dashboard", section: "OPERATIONS", icon: "📊" },
  { label: "S05 Calendar", href: "/calendar", section: "OPERATIONS", icon: "📅" },
  { label: "S06 Appointments", href: "/appointments", section: "OPERATIONS", icon: "📑" },
  { label: "S08 Residents", href: "/residents", section: "OPERATIONS", icon: "👥" },
  { label: "S10 Notes & Preferences", href: "/notes", section: "OPERATIONS", icon: "📝" },
  { label: "S11 Calls History", href: "/calls", section: "OPERATIONS", icon: "📞" },
  { label: "S13 Handoff Queue", href: "/handoffs", section: "OPERATIONS", icon: "🚨" },

  // Research
  { label: "S14 Evaluation Arms", href: "/evaluation", section: "RESEARCH", icon: "🔬" },
  { label: "S16 Experiment Launcher", href: "/experiments/new", section: "RESEARCH", icon: "🧪" },
  { label: "S17 System Settings", href: "/settings", section: "RESEARCH", icon: "⚙️" },
];

export const AppSidebar: React.FC = () => {
  const pathname = usePathname();

  const renderSection = (title: string, items: NavItem[]) => (
    <div style={{ marginBottom: "20px" }}>
      <div
        style={{
          padding: "4px 16px",
          fontSize: "11px",
          fontWeight: 700,
          color: "#9CA3AF",
          letterSpacing: "0.08em",
          textTransform: "uppercase",
        }}
      >
        {title}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "2px", marginTop: "4px" }}>
        {items.map((it) => {
          const isActive = pathname === it.href;
          return (
            <Link
              key={it.href}
              href={it.href}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "10px",
                padding: "8px 16px",
                fontSize: "13px",
                fontWeight: isActive ? 600 : 500,
                color: isActive ? "#5D5FEF" : "#4B5563",
                backgroundColor: isActive ? "#EEF2FF" : "transparent",
                borderRadius: "6px",
                textDecoration: "none",
                transition: "all 0.15s ease",
              }}
            >
              <span>{it.icon}</span>
              <span>{it.label}</span>
            </Link>
          );
        })}
      </div>
    </div>
  );

  return (
    <aside
      style={{
        width: "260px",
        minWidth: "260px",
        backgroundColor: "#FFFFFF",
        borderRight: "1px solid #E5E7EB",
        display: "flex",
        flexDirection: "column",
        height: "100vh",
        position: "sticky",
        top: 0,
        overflowY: "auto",
      }}
    >
      <div
        style={{
          padding: "20px 16px",
          borderBottom: "1px solid #E5E7EB",
          display: "flex",
          alignItems: "center",
          gap: "10px",
        }}
      >
        <span
          style={{
            width: "32px",
            height: "32px",
            borderRadius: "8px",
            backgroundColor: "#5D5FEF",
            color: "#FFFFFF",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontWeight: 800,
            fontSize: "16px",
          }}
        >
          M
        </span>
        <div>
          <div style={{ fontWeight: 700, fontSize: "15px", color: "#111827" }}>MIRA Voice</div>
          <div style={{ fontSize: "11px", color: "#6B7280" }}>Commit-Aware Agent</div>
        </div>
      </div>

      <nav style={{ padding: "16px 8px", flex: 1 }}>
        {renderSection(
          "Caller Journey",
          navItems.filter((i) => i.section === "JOURNEY")
        )}
        {renderSection(
          "Operations",
          navItems.filter((i) => i.section === "OPERATIONS")
        )}
        {renderSection(
          "Research & Verification",
          navItems.filter((i) => i.section === "RESEARCH")
        )}
      </nav>

      {/* Rule 01 & Constitution: Database labeled strictly as PostgreSQL 16 (never Supabase) */}
      <footer
        style={{
          padding: "14px 16px",
          borderTop: "1px solid #E5E7EB",
          fontSize: "11px",
          color: "#6B7280",
          backgroundColor: "#F9FAFB",
        }}
      >
        <div style={{ fontWeight: 600, color: "#374151" }}>PostgreSQL 16 Engine</div>
        <div style={{ fontSize: "10px", marginTop: "2px" }}>GiST Exclusion • Zero Supabase Lock-In</div>
      </footer>
    </aside>
  );
};
