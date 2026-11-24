# Google Antigravity IDE — Setup & Execution Guide

This package contains the **distilled, executable engineering specification** for the **Commit-Aware Voice Agent** (`MIRA` / synthetic residential maintenance scheduling instrument), extracted from the project specification PDFs and architecture diagrams with all academic literature reviews and thesis prose removed.

## 1. Archive Structure (Antigravity IDE Native Layout)

```text
.
├── GEMINI.md                                    # Always-on Antigravity IDE constitution (highest precedence)
├── AGENTS.md                                    # Always-on project invariants, stack pins, topology & boundaries
├── README_ANTIGRAVITY_SETUP.md                  # This setup guide
├── docs/
│   └── ENGINEERING_SPEC_MASTER.md               # Consolidated technical blueprint (backend, UI, voice, harness)
└── .agents/
    ├── rules/
    │   ├── 00-database-and-concurrency.md       # Glob-triggered SQL, locking, Redis & RFC 9457 rules
    │   └── 01-ui-and-speech-safety.md           # Glob-triggered Indigo UI, mockup corrections & speech gate rules
    └── skills/
        ├── build-phase/SKILL.md                 # Slash command: /build-phase (Phase 0 to Phase 9 execution)
        ├── phase-review/SKILL.md                # Slash command: /phase-review (Skeptical post-phase invariant audit)
        ├── backend-protocol/SKILL.md            # Domain model, orthogonal states, receipts, permits & workers
        ├── frontend-ui-spec/SKILL.md            # Next.js 17-route specification, components & Playwright matrix
        ├── voice-and-livekit/SKILL.md           # LiveKit adapter, STT->Intent->TTS cascade, playback & SIP hooks
        └── research-harness/SKILL.md            # Provider simulator, P0-P9 barriers, B0-P2 arms & oracle
```

> **Note on Antigravity IDE Conventions:** Antigravity loads `GEMINI.md` and `AGENTS.md` automatically at session start, activates `.agents/rules/*.md` via `glob` triggers when matching files are touched, and indexes `.agents/skills/*/SKILL.md` for both automatic progressive disclosure and explicit `/` slash commands.

---

## 2. How to Use in Google Antigravity IDE

1. **Extract into your repository root:** Unzip this archive directly into the root folder of your workspace so `GEMINI.md`, `AGENTS.md`, `docs/`, and `.agents/` sit at the top level.
2. **Open Workspace & Agent Manager:** Open the folder in Antigravity IDE and open the **Agent Manager** (`Ctrl+E` on Windows/Linux, `Cmd+E` on macOS).
3. **Verify Customizations:** Click the `...` menu in the Agent panel -> **Customizations** -> confirm that `GEMINI.md`, `AGENTS.md`, both rules, and all 6 skills appear under **Workspace**.
4. **Build Strictly One Phase at a Time:**
   - Start with Phase 0:
     ```text
     /build-phase Implement Phase 0 (Repository, ADRs, locked dependencies, Docker Compose, health checks, and CI).
     ```
   - Review Antigravity's **Implementation Plan Artifact** before approving edits.
   - After Phase 0 completes and generates `artifacts/phase-0-report.md`, run the skeptical audit in a fresh conversation:
     ```text
     /phase-review Review Phase 0 against all invariants and exit gates.
     ```
   - Advance sequentially through **Phase 1 -> Phase 2 -> Phase 3 -> Phase 4 -> Phase 5 -> Phase 6 -> Phase 7 -> Phase 8 -> Phase 9**.

---

## 3. Recommended Prompt Template per Phase

```text
/build-phase Implement Phase <N> only.
Read AGENTS.md, docs/ENGINEERING_SPEC_MASTER.md, and the relevant skill in .agents/skills/ before editing.
Follow the pre-coding checklist, enforce all 12 invariants, pass all exit gates, and write artifacts/phase-<N>-report.md.
```
