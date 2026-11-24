import type { Metadata } from "next";
import React from "react";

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
      <body style={{ margin: 0, fontFamily: "sans-serif", backgroundColor: "#F9FAFB" }}>
        {children}
      </body>
    </html>
  );
}
