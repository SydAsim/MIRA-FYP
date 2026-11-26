"use client";

import React, { useEffect, useState } from "react";
import { api } from "../../lib/api-client";
import { StatusChip } from "../../components/StatusChip";
import type { ResidentNote } from "../../lib/types";

export default function NotesPage() {
  const [notes, setNotes] = useState<ResidentNote[]>([]);
  const [loading, setLoading] = useState(true);

  // New note form
  const [residentId, setResidentId] = useState("");
  const [category, setCategory] = useState("scheduling_preference");
  const [provenance, setProvenance] = useState("HUMAN");
  const [content, setContent] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadNotes = () => {
    setLoading(true);
    api
      .listNotes()
      .then((data) => {
        setNotes(data);
        setLoading(false);
      })
      .catch((err) => {
        console.warn("Using fallback notes:", err);
        setNotes([
          {
            id: "n-1",
            resident_id: "res-1",
            category: "scheduling_preference",
            provenance: "CALL_EXTRACTED",
            content: "Resident prefers appointments between 2 PM and 5 PM on weekdays.",
            utterance_span: "I work mornings, afternoons around 3 or 4 work best",
            superseded_at: null,
            created_at: new Date(Date.now() - 3600000).toISOString(),
          },
          {
            id: "n-2",
            resident_id: "res-1",
            category: "access_instruction",
            provenance: "HUMAN",
            content: "Front door keycard is located at the security reception.",
            utterance_span: null,
            superseded_at: null,
            created_at: new Date(Date.now() - 7200000).toISOString(),
          },
        ]);
        setLoading(false);
      });
  };

  useEffect(() => {
    loadNotes();
  }, []);

  const handleCreateNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!content.trim() || isSubmitting) return;
    setIsSubmitting(true);

    try {
      await api.createNote({
        resident_id: residentId || "00000000-0000-0000-0000-000000000002",
        category,
        provenance,
        content: content.trim(),
      });
      setContent("");
      loadNotes();
    } catch (err) {
      console.error("Failed to add note:", err);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div style={{ maxWidth: "1000px", margin: "0 auto" }}>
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
            S10 • SCOPED NOTES & PREFERENCES
          </span>
        </div>
        <h1 style={{ fontSize: "24px", fontWeight: 800, color: "#111827", margin: 0 }}>
          Resident Preferences &amp; Access Notes
        </h1>
        <p style={{ fontSize: "14px", color: "#4B5563", marginTop: "4px" }}>
          Scoped preferences tracked with provenance (HUMAN vs CALL_EXTRACTED) and utterance spans.
        </p>
      </div>

      {/* Add Note Form */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1px solid #E5E7EB",
          borderRadius: "10px",
          padding: "20px",
          marginBottom: "24px",
          boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
        }}
      >
        <div style={{ fontSize: "15px", fontWeight: 700, color: "#111827", marginBottom: "12px" }}>
          Add Scoped Preference or Instruction
        </div>

        <form onSubmit={handleCreateNote} style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "12px" }}>
            <div>
              <label style={{ fontSize: "12px", fontWeight: 600, color: "#4B5563" }}>Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                style={{
                  width: "100%",
                  padding: "8px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                }}
              >
                <option value="scheduling_preference">scheduling_preference</option>
                <option value="access_instruction">access_instruction</option>
                <option value="maintenance_context">maintenance_context</option>
                <option value="communication_preference">communication_preference</option>
                <option value="follow_up">follow_up</option>
              </select>
            </div>

            <div>
              <label style={{ fontSize: "12px", fontWeight: 600, color: "#4B5563" }}>Provenance</label>
              <select
                value={provenance}
                onChange={(e) => setProvenance(e.target.value)}
                style={{
                  width: "100%",
                  padding: "8px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                }}
              >
                <option value="HUMAN">HUMAN (Staff)</option>
                <option value="CALL_EXTRACTED">CALL_EXTRACTED (Voice)</option>
                <option value="SYSTEM">SYSTEM</option>
              </select>
            </div>

            <div>
              <label style={{ fontSize: "12px", fontWeight: 600, color: "#4B5563" }}>Resident UUID</label>
              <input
                type="text"
                placeholder="Optional / default seed"
                value={residentId}
                onChange={(e) => setResidentId(e.target.value)}
                style={{
                  width: "100%",
                  padding: "8px",
                  borderRadius: "6px",
                  border: "1px solid #D1D5DB",
                  marginTop: "4px",
                  fontSize: "13px",
                  fontFamily: "JetBrains Mono, monospace",
                }}
              />
            </div>
          </div>

          <div>
            <label style={{ fontSize: "12px", fontWeight: 600, color: "#4B5563" }}>Note Content</label>
            <textarea
              rows={2}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="e.g., Gate code is #4412; call ahead 15 minutes before arrival."
              style={{
                width: "100%",
                padding: "8px 12px",
                borderRadius: "6px",
                border: "1px solid #D1D5DB",
                marginTop: "4px",
                fontSize: "13px",
                fontFamily: "sans-serif",
              }}
            />
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button
              type="submit"
              disabled={isSubmitting || !content.trim()}
              style={{
                padding: "8px 18px",
                borderRadius: "6px",
                backgroundColor: "#5D5FEF",
                color: "#FFFFFF",
                fontSize: "13px",
                fontWeight: 600,
                border: "none",
                cursor: isSubmitting || !content.trim() ? "not-allowed" : "pointer",
              }}
            >
              {isSubmitting ? "Saving..." : "Save Note"}
            </button>
          </div>
        </form>
      </div>

      {/* Notes List */}
      <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
        {loading ? (
          <div style={{ color: "#6B7280" }}>Loading notes...</div>
        ) : (
          notes.map((n) => (
            <div
              key={n.id}
              style={{
                backgroundColor: "#FFFFFF",
                border: "1px solid #E5E7EB",
                borderRadius: "8px",
                padding: "16px 20px",
                boxShadow: "0 1px 2px rgba(0,0,0,0.03)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "8px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <StatusChip
                    label={n.category}
                    variant={n.provenance === "CALL_EXTRACTED" ? "violet" : "gray"}
                  />
                  <span
                    style={{
                      fontSize: "11px",
                      fontWeight: 600,
                      color: "#6B7280",
                    }}
                  >
                    Provenance: {n.provenance}
                  </span>
                </div>
                <span style={{ fontSize: "11px", color: "#9CA3AF" }}>
                  {new Date(n.created_at).toLocaleString()}
                </span>
              </div>

              <div style={{ fontSize: "14px", color: "#111827", lineHeight: 1.5 }}>
                {n.content}
              </div>

              {n.utterance_span && (
                <div
                  style={{
                    marginTop: "8px",
                    padding: "6px 10px",
                    backgroundColor: "#F9FAFB",
                    borderRadius: "4px",
                    fontSize: "11px",
                    color: "#6B7280",
                    fontStyle: "italic",
                  }}
                >
                  Utterance: &quot;{n.utterance_span}&quot;
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
