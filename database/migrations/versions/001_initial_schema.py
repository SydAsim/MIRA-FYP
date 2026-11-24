"""Initial database schema with 30 tables, btree_gist, and constraints.

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-11-25 01:45:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_STATEMENTS = [
    # 0. Enable btree_gist extension
    "CREATE EXTENSION IF NOT EXISTS btree_gist;",
    # 1. Identity & Calls
    """
    CREATE TABLE actors (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(255) NOT NULL,
        role VARCHAR(64) NOT NULL CHECK (role IN ('RESIDENT', 'PROPERTY_MANAGER', 'DISPATCHER', 'SYSTEM', 'ASSISTANT')),
        email VARCHAR(255),
        phone VARCHAR(64),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE properties (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(255) NOT NULL,
        address VARCHAR(512) NOT NULL,
        timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Karachi',
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE residents (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        actor_id UUID NOT NULL REFERENCES actors(id) ON DELETE RESTRICT,
        first_name VARCHAR(128) NOT NULL,
        last_name VARCHAR(128) NOT NULL,
        phone VARCHAR(64) NOT NULL,
        email VARCHAR(255),
        unit_number VARCHAR(64) NOT NULL,
        access_instructions TEXT NOT NULL DEFAULT '',
        communication_preference VARCHAR(64) NOT NULL DEFAULT 'VOICE' CHECK (communication_preference IN ('VOICE', 'SMS', 'EMAIL')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE call_sessions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        actor_id UUID NOT NULL REFERENCES actors(id) ON DELETE RESTRICT,
        resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE RESTRICT,
        property_id UUID NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
        livekit_room VARCHAR(255) NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'COMPLETED', 'DISCONNECTED', 'FAILED')),
        conversation_phase VARCHAR(64) NOT NULL DEFAULT 'LISTENING' CHECK (conversation_phase IN ('LISTENING', 'INTERPRETING', 'CLARIFYING', 'SPEAKING_PROGRESS', 'SPEAKING_OUTCOME', 'YIELDING', 'CLOSED')),
        recording_consent BOOLEAN NOT NULL DEFAULT true,
        started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        ended_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE utterances (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
        speaker VARCHAR(64) NOT NULL CHECK (speaker IN ('CALLER', 'ASSISTANT', 'SYSTEM')),
        transcript TEXT NOT NULL,
        confidence FLOAT,
        audio_start_ms INTEGER NOT NULL DEFAULT 0,
        audio_end_ms INTEGER NOT NULL DEFAULT 0,
        is_final BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    # 2. Intent
    """
    CREATE TABLE workflows (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE RESTRICT,
        resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE RESTRICT,
        current_revision INTEGER NOT NULL DEFAULT 0,
        version INTEGER NOT NULL DEFAULT 1,
        status VARCHAR(64) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'COMPLETED', 'CANCELLED', 'ESCALATED')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE intent_revisions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        revision_no INTEGER NOT NULL,
        intent_type VARCHAR(64) NOT NULL CHECK (intent_type IN ('BOOK_APPOINTMENT', 'RESCHEDULE_APPOINTMENT', 'CANCEL_APPOINTMENT', 'CHECK_STATUS', 'GENERAL_INQUIRY')),
        change_category VARCHAR(64) NOT NULL CHECK (change_category IN ('INITIAL', 'PARAMETER_CORRECTION', 'REPLACEMENT', 'RETRACTION', 'ADDITIVE_COMPATIBLE', 'CONFLICTING_CHANGE', 'UNRELATED')),
        parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
        source_utterance_id UUID REFERENCES utterances(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        CONSTRAINT uq_intent_revisions_workflow_revision UNIQUE (workflow_id, revision_no)
    );
    """,
    # 3. Execution
    """
    CREATE TABLE operations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        intent_revision INTEGER NOT NULL,
        idempotency_key VARCHAR(255) NOT NULL UNIQUE,
        request_hash VARCHAR(64) NOT NULL,
        operation_type VARCHAR(64) NOT NULL CHECK (operation_type IN ('CREATE_APPOINTMENT', 'RESCHEDULE_APPOINTMENT', 'CANCEL_APPOINTMENT', 'COMPENSATE_OPERATION')),
        processing_phase VARCHAR(64) NOT NULL DEFAULT 'DRAFT' CHECK (processing_phase IN ('DRAFT', 'READY', 'DISPATCH_RECORDED', 'RESPONSE_RECEIVED', 'VERIFYING', 'RECONCILING', 'COMPENSATING', 'TERMINAL')),
        effect_knowledge VARCHAR(64) NOT NULL DEFAULT 'NOT_ATTEMPTED' CHECK (effect_knowledge IN ('NOT_ATTEMPTED', 'ABSENT', 'PRESENT', 'PARTIAL', 'UNKNOWN', 'COMPENSATED')),
        applicability VARCHAR(64) NOT NULL DEFAULT 'CURRENT' CHECK (applicability IN ('CURRENT', 'SUPERSEDED', 'REUSABLE', 'INCOMPATIBLE')),
        speech_eligibility VARCHAR(64) NOT NULL DEFAULT 'BLOCKED' CHECK (speech_eligibility IN ('BLOCKED', 'PROGRESS_ONLY', 'CLAIM_PERMITTED', 'REPAIR_REQUIRED')),
        reconciliation_required BOOLEAN NOT NULL DEFAULT false,
        lock_version INTEGER NOT NULL DEFAULT 1,
        dispatch_recorded_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE operation_attempts (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        operation_id UUID NOT NULL REFERENCES operations(id) ON DELETE CASCADE,
        attempt_no INTEGER NOT NULL,
        endpoint_url VARCHAR(512) NOT NULL,
        request_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        response_status INTEGER,
        response_body JSONB,
        error_message TEXT,
        started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        finished_at TIMESTAMPTZ,
        CONSTRAINT uq_operation_attempts_op_attempt UNIQUE (operation_id, attempt_no)
    );
    """,
    """
    CREATE TABLE effect_ledger (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        operation_id UUID REFERENCES operations(id) ON DELETE SET NULL,
        entity_type VARCHAR(64) NOT NULL,
        entity_id UUID NOT NULL,
        effect_action VARCHAR(64) NOT NULL CHECK (effect_action IN ('CREATED', 'MODIFIED', 'CANCELLED', 'COMPENSATED')),
        before_state JSONB,
        after_state JSONB NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE reconciliation_jobs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        job_type VARCHAR(64) NOT NULL CHECK (job_type IN ('DISPATCH_OPERATION', 'VERIFY_OPERATION', 'RECONCILE_OPERATION', 'COMPENSATE_OPERATION', 'AUTHORIZE_CLAIM', 'REPAIR_SPEECH', 'DELIVER_OUTBOX', 'ESCALATE_UNRESOLVED')),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        operation_id UUID REFERENCES operations(id) ON DELETE CASCADE,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
        next_run_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        lease_owner VARCHAR(128),
        lease_until TIMESTAMPTZ,
        retry_count INTEGER NOT NULL DEFAULT 0,
        max_retries INTEGER NOT NULL DEFAULT 5,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    # 4. Domain
    """
    CREATE TABLE maintenance_tickets (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE RESTRICT,
        property_id UUID NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
        category VARCHAR(64) NOT NULL CHECK (category IN ('PLUMBING', 'ELECTRICAL', 'HVAC', 'APPLIANCE', 'STRUCTURAL', 'OTHER')),
        priority VARCHAR(64) NOT NULL DEFAULT 'STANDARD' CHECK (priority IN ('LOW', 'STANDARD', 'URGENT')),
        title VARCHAR(255) NOT NULL,
        description TEXT NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'SCHEDULED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')),
        lock_version INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE appointments (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        ticket_id UUID NOT NULL REFERENCES maintenance_tickets(id) ON DELETE RESTRICT,
        resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE RESTRICT,
        contractor_id UUID NOT NULL,
        slot_start TIMESTAMPTZ NOT NULL,
        slot_end TIMESTAMPTZ NOT NULL,
        iana_timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Karachi',
        status VARCHAR(64) NOT NULL DEFAULT 'HELD' CHECK (status IN ('HELD', 'CONFIRMED', 'CANCELLED', 'RESCHEDULED', 'COMPENSATED')),
        lock_version INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        CONSTRAINT chk_slot_order CHECK (slot_end > slot_start),
        CONSTRAINT exclude_overlapping_active_appointments EXCLUDE USING gist (
            contractor_id WITH =,
            tstzrange(slot_start, slot_end) WITH &&
        ) WHERE (status IN ('HELD', 'CONFIRMED'))
    );
    """,
    # 5. Evidence
    """
    CREATE TABLE verification_receipts (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        operation_id UUID NOT NULL REFERENCES operations(id) ON DELETE CASCADE,
        intent_revision INTEGER NOT NULL,
        result VARCHAR(64) NOT NULL CHECK (result IN ('SATISFIED', 'VIOLATED', 'UNKNOWN')),
        observed_resource_version INTEGER NOT NULL,
        evidence_source VARCHAR(64) NOT NULL CHECK (evidence_source IN ('AUTHORITATIVE_DB', 'PROVIDER_API', 'PROVIDER_RECONCILIATION')),
        valid_from TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        valid_until TIMESTAMPTZ NOT NULL,
        invalidated_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE evidence_items (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        receipt_id UUID NOT NULL REFERENCES verification_receipts(id) ON DELETE CASCADE,
        predicate_type VARCHAR(64) NOT NULL,
        query_hash VARCHAR(64) NOT NULL,
        source_version INTEGER NOT NULL,
        observed_state JSONB NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    # 6. Speech
    """
    CREATE TABLE claims (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        intent_revision INTEGER NOT NULL,
        claim_type VARCHAR(64) NOT NULL CHECK (claim_type IN ('APPOINTMENT_CONFIRMATION', 'APPOINTMENT_RESCHEDULED', 'APPOINTMENT_CANCELLED', 'PROGRESS_UPDATE', 'UNCERTAINTY_DISCLOSURE')),
        semantic_predicates JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE claim_permits (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        claim_id UUID NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
        receipt_id UUID NOT NULL REFERENCES verification_receipts(id) ON DELETE CASCADE,
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        intent_revision INTEGER NOT NULL,
        state VARCHAR(64) NOT NULL DEFAULT 'AUTHORIZED' CHECK (state IN ('AUTHORIZED', 'QUEUED', 'PUBLISHED', 'CONSUMED', 'INVALIDATED')),
        template_id VARCHAR(128) NOT NULL,
        allowed_variables JSONB NOT NULL DEFAULT '{}'::jsonb,
        expires_at TIMESTAMPTZ NOT NULL,
        invalidated_at TIMESTAMPTZ,
        consumed_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE audio_segments (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
        claim_permit_id UUID REFERENCES claim_permits(id) ON DELETE SET NULL,
        segment_type VARCHAR(64) NOT NULL CHECK (segment_type IN ('PROGRESS', 'DECISIVE_OUTCOME', 'CLARIFICATION', 'GREETING', 'REPAIR')),
        rendered_text TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE playback_events (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        audio_segment_id UUID NOT NULL REFERENCES audio_segments(id) ON DELETE CASCADE,
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
        event_type VARCHAR(64) NOT NULL CHECK (event_type IN ('QUEUED', 'STARTED', 'PARTLY_PLAYED', 'COMPLETED', 'INTERRUPTED')),
        played_ms INTEGER NOT NULL DEFAULT 0,
        client_timestamp TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE repair_obligations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
        stale_segment_id UUID NOT NULL REFERENCES audio_segments(id) ON DELETE CASCADE,
        stale_intent_revision INTEGER NOT NULL,
        current_intent_revision INTEGER NOT NULL,
        reason VARCHAR(255) NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'IN_PROGRESS', 'RESOLVED', 'ESCALATED')),
        resolution_receipt_id UUID REFERENCES verification_receipts(id) ON DELETE SET NULL,
        resolved_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    # 7. Handoff
    """
    CREATE TABLE handoffs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        call_session_id UUID NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
        reason VARCHAR(255) NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'ACKNOWLEDGED', 'RESOLVED')),
        priority VARCHAR(64) NOT NULL DEFAULT 'URGENT' CHECK (priority IN ('STANDARD', 'URGENT')),
        known_facts JSONB NOT NULL DEFAULT '{}'::jsonb,
        unknown_facts JSONB NOT NULL DEFAULT '{}'::jsonb,
        assigned_to VARCHAR(255),
        resolved_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    # 8. Events
    """
    CREATE TABLE workflow_events (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        workflow_sequence INTEGER NOT NULL,
        event_type VARCHAR(128) NOT NULL,
        intent_revision INTEGER NOT NULL,
        operation_id UUID REFERENCES operations(id) ON DELETE SET NULL,
        payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        CONSTRAINT uq_workflow_events_sequence UNIQUE (workflow_id, workflow_sequence)
    );
    """,
    """
    CREATE TABLE outbox (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        event_id UUID NOT NULL REFERENCES workflow_events(id) ON DELETE CASCADE,
        destination VARCHAR(128) NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'DELIVERED', 'FAILED')),
        retry_count INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE inbox_deliveries (
        consumer VARCHAR(128) NOT NULL,
        event_id UUID NOT NULL REFERENCES workflow_events(id) ON DELETE CASCADE,
        delivered_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY (consumer, event_id)
    );
    """,
    # 9. Research
    """
    CREATE TABLE evaluation_runs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(255) NOT NULL,
        system_arm VARCHAR(64) NOT NULL CHECK (system_arm IN ('B0', 'B1', 'B2', 'B3', 'P1', 'P2')),
        config_hash VARCHAR(64) NOT NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE scenario_cases (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        evaluation_run_id UUID NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
        scenario_name VARCHAR(255) NOT NULL,
        seed BIGINT NOT NULL,
        target_intent JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE executions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        scenario_case_id UUID NOT NULL REFERENCES scenario_cases(id) ON DELETE CASCADE,
        workflow_id UUID REFERENCES workflows(id) ON DELETE SET NULL,
        call_session_id UUID REFERENCES call_sessions(id) ON DELETE SET NULL,
        status VARCHAR(64) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'TIMED_OUT')),
        duration_ms INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE fault_occurrences (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        execution_id UUID NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
        barrier_id VARCHAR(64) NOT NULL CHECK (barrier_id IN ('P0', 'P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9')),
        action_taken VARCHAR(128) NOT NULL,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE oracle_results (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        execution_id UUID NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
        correction_success BOOLEAN NOT NULL,
        duplicate_effect BOOLEAN NOT NULL,
        stale_confirmation BOOLEAN NOT NULL,
        grade VARCHAR(64) NOT NULL CHECK (grade IN ('PASS', 'FAIL', 'INCONCLUSIVE')),
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
    """
    CREATE TABLE metrics (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        evaluation_run_id UUID NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
        metric_name VARCHAR(128) NOT NULL,
        metric_value FLOAT NOT NULL,
        sample_size INTEGER NOT NULL DEFAULT 1,
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """,
]

DOWNGRADE_STATEMENTS = [
    "DROP TABLE IF EXISTS metrics CASCADE;",
    "DROP TABLE IF EXISTS oracle_results CASCADE;",
    "DROP TABLE IF EXISTS fault_occurrences CASCADE;",
    "DROP TABLE IF EXISTS executions CASCADE;",
    "DROP TABLE IF EXISTS scenario_cases CASCADE;",
    "DROP TABLE IF EXISTS evaluation_runs CASCADE;",
    "DROP TABLE IF EXISTS inbox_deliveries CASCADE;",
    "DROP TABLE IF EXISTS outbox CASCADE;",
    "DROP TABLE IF EXISTS workflow_events CASCADE;",
    "DROP TABLE IF EXISTS handoffs CASCADE;",
    "DROP TABLE IF EXISTS repair_obligations CASCADE;",
    "DROP TABLE IF EXISTS playback_events CASCADE;",
    "DROP TABLE IF EXISTS audio_segments CASCADE;",
    "DROP TABLE IF EXISTS claim_permits CASCADE;",
    "DROP TABLE IF EXISTS claims CASCADE;",
    "DROP TABLE IF EXISTS evidence_items CASCADE;",
    "DROP TABLE IF EXISTS verification_receipts CASCADE;",
    "DROP TABLE IF EXISTS appointments CASCADE;",
    "DROP TABLE IF EXISTS maintenance_tickets CASCADE;",
    "DROP TABLE IF EXISTS reconciliation_jobs CASCADE;",
    "DROP TABLE IF EXISTS effect_ledger CASCADE;",
    "DROP TABLE IF EXISTS operation_attempts CASCADE;",
    "DROP TABLE IF EXISTS operations CASCADE;",
    "DROP TABLE IF EXISTS intent_revisions CASCADE;",
    "DROP TABLE IF EXISTS workflows CASCADE;",
    "DROP TABLE IF EXISTS utterances CASCADE;",
    "DROP TABLE IF EXISTS call_sessions CASCADE;",
    "DROP TABLE IF EXISTS residents CASCADE;",
    "DROP TABLE IF EXISTS properties CASCADE;",
    "DROP TABLE IF EXISTS actors CASCADE;",
]


def upgrade() -> None:
    for stmt in UPGRADE_STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    for stmt in DOWNGRADE_STATEMENTS:
        op.execute(stmt)
