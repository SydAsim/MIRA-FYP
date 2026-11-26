import React from "react";
import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { StatusChip } from "../src/components/StatusChip";
import { ThreeValuedResult } from "../src/components/ThreeValuedResult";
import { FreshnessBadge } from "../src/components/FreshnessBadge";
import { ApplicabilityBadge } from "../src/components/ApplicabilityBadge";
import { RevisionBadge } from "../src/components/RevisionBadge";
import { ConflictDialog } from "../src/components/ConflictDialog";
import { RepairAlert } from "../src/components/RepairAlert";
import { ProblemDetailsPanel } from "../src/components/ProblemDetailsPanel";
import { AppSidebar } from "../src/components/AppSidebar";

function cleanHtml(raw: string): string {
  return raw.replace(/<!--.*?-->/g, "");
}

describe("Indigo Intelligence Shared Components", () => {
  it("StatusChip renders with label and accessible dot", () => {
    const html = cleanHtml(
      renderToString(
        React.createElement(StatusChip, { label: "SATISFIED", variant: "emerald", icon: "✓" })
      )
    );
    expect(html).toContain("SATISFIED");
    expect(html).toContain("✓");
  });

  it("ThreeValuedResult renders SATISFIED, VIOLATED, and UNKNOWN with evidence source", () => {
    const satisfiedHtml = cleanHtml(
      renderToString(
        React.createElement(ThreeValuedResult, {
          result: "SATISFIED",
          evidenceSource: "POSTGRES_EXCLUSION_LOCK",
          observedVersion: 2,
        })
      )
    );
    expect(satisfiedHtml).toContain("SATISFIED");
    expect(satisfiedHtml).toContain("POSTGRES_EXCLUSION_LOCK");
    expect(satisfiedHtml).toContain("(v2)");

    const violatedHtml = cleanHtml(
      renderToString(
        React.createElement(ThreeValuedResult, { result: "VIOLATED", evidenceSource: "PROVIDER_API" })
      )
    );
    expect(violatedHtml).toContain("VIOLATED");
    expect(violatedHtml).toContain("PROVIDER_API");

    const unknownHtml = cleanHtml(
      renderToString(
        React.createElement(ThreeValuedResult, { result: "UNKNOWN" })
      )
    );
    expect(unknownHtml).toContain("UNKNOWN");
    expect(unknownHtml).toContain("reconciling / unverified");
  });

  it("FreshnessBadge correctly identifies FRESH, EXPIRED, and INVALIDATED", () => {
    const freshHtml = cleanHtml(
      renderToString(
        React.createElement(FreshnessBadge, {
          validFrom: new Date(Date.now() - 10000).toISOString(),
          validUntil: new Date(Date.now() + 60000).toISOString(),
        })
      )
    );
    expect(freshHtml).toContain("FRESH");

    const expiredHtml = cleanHtml(
      renderToString(
        React.createElement(FreshnessBadge, {
          validFrom: new Date(Date.now() - 60000).toISOString(),
          validUntil: new Date(Date.now() - 10000).toISOString(),
        })
      )
    );
    expect(expiredHtml).toContain("EXPIRED");

    const invalidatedHtml = cleanHtml(
      renderToString(
        React.createElement(FreshnessBadge, {
          validFrom: new Date(Date.now() - 60000).toISOString(),
          validUntil: new Date(Date.now() + 60000).toISOString(),
          invalidatedAt: new Date().toISOString(),
        })
      )
    );
    expect(invalidatedHtml).toContain("INVALIDATED");
  });

  it("ApplicabilityBadge verifies intent revision matching", () => {
    const applicableHtml = cleanHtml(
      renderToString(
        React.createElement(ApplicabilityBadge, { workflowRevision: 2, receiptRevision: 2 })
      )
    );
    expect(applicableHtml).toContain("APPLICABLE (rev 2)");

    const supersededHtml = cleanHtml(
      renderToString(
        React.createElement(ApplicabilityBadge, { workflowRevision: 3, receiptRevision: 1 })
      )
    );
    expect(supersededHtml).toContain("SUPERSEDED (rev 1 vs current 3)");
  });

  it("RevisionBadge renders revision numbers", () => {
    const html = cleanHtml(
      renderToString(
        React.createElement(RevisionBadge, { revision: 4, isCurrent: true })
      )
    );
    expect(html).toContain("rev 4");
  });

  it("ConflictDialog renders RFC 9457 expected vs current versions", () => {
    const html = cleanHtml(
      renderToString(
        React.createElement(ConflictDialog, {
          isOpen: true,
          problem: {
            status: 409,
            type: "https://mira.agent/problems/stale-resource-version",
            title: "Stale Resource Version Conflict",
            detail: "Optimistic lock rejected update.",
            instance: "/v1/appointments/123",
            trace_id: "trace-abc",
            expected_version: 1,
            current_version: 2,
          },
          onClose: () => {},
          onReload: () => {},
        })
      )
    );
    expect(html).toContain("Stale Resource Version Conflict");
    expect(html).toContain("Expected Resource Version: 1");
    expect(html).toContain("Current Database Version: 2");
    expect(html).toContain("Refetch Authoritative State");
  });

  it("RepairAlert renders active obligation count and PostgreSQL persistence label", () => {
    const html = cleanHtml(
      renderToString(React.createElement(RepairAlert, { count: 2 }))
    );
    expect(html).toContain("Active Repair Obligation (2)");
    expect(html).toContain("POSTGRES-DURABLE");
  });

  it("ProblemDetailsPanel displays RFC 9457 problem fields", () => {
    const html = cleanHtml(
      renderToString(
        React.createElement(ProblemDetailsPanel, {
          problem: {
            status: 404,
            type: "https://mira.agent/problems/not-found",
            title: "Resource Not Found",
            detail: "The requested appointment was not found",
            instance: "/v1/appointments/appt-999",
            trace_id: "trace-xyz",
          },
        })
      )
    );
    expect(html).toContain("RFC 9457 Error (404)");
    expect(html).toContain("Resource Not Found");
    expect(html).toContain("trace-xyz");
  });

  it("AppSidebar enforces Rule 01 Constitution: strictly labeled PostgreSQL 16 (never Supabase)", () => {
    const html = cleanHtml(renderToString(React.createElement(AppSidebar)));
    expect(html).toContain("PostgreSQL 16 Engine");
    expect(html).toContain("Zero Supabase Lock-In");
    expect(html).not.toContain("Supabase-dependent");
  });
});
