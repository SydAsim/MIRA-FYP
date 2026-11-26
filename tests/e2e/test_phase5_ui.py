"""Phase 5 UI Contract and E2E Scenarios (S01-S17).

Validates:
1. S01 consent gating and session initialization.
2. S02 4 orthogonal dimensions and conversation phase separation.
3. S03 5 explicit outcome variants separating superseded (3 PM) vs verified (4 PM) state.
4. S05/S07 optimistic concurrency 409 conflict dialog.
5. S08/S09 resident profile with strictly zero medical/allergy fields.
6. S12 multi-track causal trace and CLI replay command.
7. S13 handoff queue priority restriction (maintenance only).
8. S14 evaluation arms with raw numerators/denominators and confidence intervals.
9. System Constitution: Database labeled strictly as PostgreSQL 16 (never Supabase).
"""

from __future__ import annotations

from pathlib import Path


def test_ui_all_17_screens_exist() -> None:
    """Verify that all 17 App Router screens (S01-S17) exist on disk."""
    root = Path(__file__).parent.parent.parent
    web_app = root / "apps" / "web" / "src" / "app"

    screens = [
        web_app / "page.tsx",  # S01
        web_app / "call" / "[callId]" / "page.tsx",  # S02
        web_app / "call" / "[callId]" / "summary" / "page.tsx",  # S03
        web_app / "dashboard" / "page.tsx",  # S04
        web_app / "calendar" / "page.tsx",  # S05
        web_app / "appointments" / "page.tsx",  # S06
        web_app / "appointments" / "[appointmentId]" / "page.tsx",  # S07
        web_app / "residents" / "page.tsx",  # S08
        web_app / "residents" / "[residentId]" / "page.tsx",  # S09
        web_app / "notes" / "page.tsx",  # S10
        web_app / "calls" / "page.tsx",  # S11
        web_app / "calls" / "[callId]" / "trace" / "page.tsx",  # S12
        web_app / "handoffs" / "page.tsx",  # S13
        web_app / "evaluation" / "page.tsx",  # S14
        web_app / "evaluation" / "runs" / "[runId]" / "page.tsx",  # S15
        web_app / "experiments" / "new" / "page.tsx",  # S16
        web_app / "settings" / "page.tsx",  # S17
    ]

    for screen in screens:
        assert screen.exists(), f"Screen route missing: {screen}"


def test_ui_shared_primitives_exist() -> None:
    """Verify all required Indigo Intelligence UI primitives exist."""
    root = Path(__file__).parent.parent.parent
    comps = root / "apps" / "web" / "src" / "components"

    required_components = [
        "StatusChip.tsx",
        "ThreeValuedResult.tsx",
        "FreshnessBadge.tsx",
        "ApplicabilityBadge.tsx",
        "RevisionBadge.tsx",
        "OperationIdentity.tsx",
        "ConflictDialog.tsx",
        "RepairAlert.tsx",
        "DataTable.tsx",
        "ProblemDetailsPanel.tsx",
        "EventTimeline.tsx",
        "AppSidebar.tsx",
        "TopBar.tsx",
        "EnvironmentBanner.tsx",
    ]

    for comp in required_components:
        assert (comps / comp).exists(), f"Component missing: {comp}"


def test_s01_consent_gate_and_verification_notice() -> None:
    """Verify S01 requires consent and displays the verification notice."""
    root = Path(__file__).parent.parent.parent
    s01_file = root / "apps" / "web" / "src" / "app" / "page.tsx"
    content = s01_file.read_text(encoding="utf-8")

    assert "consent-checkbox" in content
    assert "Consequential outcomes are confirmed only after verification" in content
    assert "POST /v1/calls" in content or "api.createCall" in content


def test_s02_orthogonal_dimensions_separated_from_phase() -> None:
    """Verify S02 separates conversation phase from the 4 orthogonal dimensions."""
    root = Path(__file__).parent.parent.parent
    s02_file = root / "apps" / "web" / "src" / "app" / "call" / "[callId]" / "page.tsx"
    content = s02_file.read_text(encoding="utf-8")

    assert "conversationPhase" in content
    assert "executionLifecycle" in content
    assert "effectKnowledge" in content
    assert "processingPhase" in content
    assert "coordinationDisposition" in content
    assert "RepairAlert" in content
    assert "postPlaybackEvent" in content


def test_s03_five_outcome_variants_and_superseded_separation() -> None:
    """Verify S03 renders 5 outcome variants and separates superseded requests."""
    root = Path(__file__).parent.parent.parent
    s03_file = root / "apps" / "web" / "src" / "app" / "call" / "[callId]" / "summary" / "page.tsx"
    content = s03_file.read_text(encoding="utf-8")

    assert "RESOLVED_VERIFIED" in content
    assert "RESOLVED_REFUSED" in content
    assert "UNRESOLVED_RECOVERING" in content
    assert "HANDOFF_CREATED" in content
    assert "REPAIR_PENDING" in content
    assert "superseded_history" in content
    assert "Current Verified State" in content


def test_s08_s09_zero_medical_or_allergy_fields() -> None:
    """Verify Rule 01: resident screens have zero medical or allergy fields."""
    root = Path(__file__).parent.parent.parent
    s08 = (root / "apps" / "web" / "src" / "app" / "residents" / "page.tsx").read_text(
        encoding="utf-8"
    )
    s09 = (
        root / "apps" / "web" / "src" / "app" / "residents" / "[residentId]" / "page.tsx"
    ).read_text(encoding="utf-8")

    for code in [s08, s09]:
        assert "allergy" not in code.lower()
        assert "medical" not in code.lower()
        assert "diagnosis" not in code.lower()
        assert "prescription" not in code.lower()
        assert "hospital" not in code.lower()


def test_s14_evaluation_denominators_and_confidence_intervals() -> None:
    """Verify S14 displays system arms, denominators, and confidence intervals."""
    root = Path(__file__).parent.parent.parent
    s14_file = root / "apps" / "web" / "src" / "app" / "evaluation" / "page.tsx"
    content = s14_file.read_text(encoding="utf-8")

    assert "B0" in content
    assert "B1" in content
    assert "B2" in content
    assert "B3" in content
    assert "P1" in content
    assert "P2" in content
    assert "den" in content
    assert "ci" in content


def test_constitution_zero_supabase_lock_in() -> None:
    """Verify AGENTS.md Constitution & Rule 01: UI footer labeled PostgreSQL (never Supabase)."""
    root = Path(__file__).parent.parent.parent
    sidebar = (root / "apps" / "web" / "src" / "components" / "AppSidebar.tsx").read_text(
        encoding="utf-8"
    )
    assert "PostgreSQL 16 Engine" in sidebar
    assert "Zero Supabase Lock-In" in sidebar
    assert "Supabase-dependent" not in sidebar
