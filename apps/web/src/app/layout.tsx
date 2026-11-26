import type { Metadata } from "next";
import React from "react";
import "./globals.css";
import { AppSidebar } from "../components/AppSidebar";
import { TopBar } from "../components/TopBar";
import { EnvironmentBanner } from "../components/EnvironmentBanner";

export const metadata: Metadata = {
  title: "MIRA — Commit-Aware Voice Agent",
  description: "Residential Maintenance Scheduling Instrument",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body style={{ margin: 0, padding: 0, backgroundColor: "#F9FAFB", display: "flex", minHeight: "100vh" }}>
        <AppSidebar />
        <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
          <EnvironmentBanner />
          <TopBar />
          <main style={{ flex: 1, padding: "24px", overflowY: "auto" }}>
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
