/**
 * TypeScript contracts for MIRA — Commit-Aware Voice Agent (Frontend apps/web).
 * Synchronized with contracts/openapi.yaml and apps/api_controller.
 * Strictly adheres to AGENTS.md, Rule 00, and Rule 01 (zero medical/allergy fields).
 */

export interface PublicConfig {
  system_name: string;
  domain: string;
  database: string;
  experiment_mode: boolean;
  default_timezone: string;
  seeds: {
    default_actor_id: string | null;
    default_resident_id: string | null;
    default_property_id: string | null;
  };
}

export type ConversationPhase =
  | "LISTENING"
  | "INTERPRETING"
  | "CLARIFYING"
  | "SPEAKING_PROGRESS"
  | "SPEAKING_OUTCOME"
  | "YIELDING"
  | "CLOSED";

export type ExecutionLifecycle =
  | "PENDING"
  | "PREPARED"
  | "DISPATCH_RECORDED"
  | "COMMITTED"
  | "ABORTED"
  | "TERMINAL";

export type EffectKnowledge =
  | "UNKNOWN"
  | "DEFINITELY_COMMITTED"
  | "DEFINITELY_NOT_COMMITTED"
  | "SUPERSEDED_AND_COMPENSATED";

export type ProcessingPhase =
  | "IDLE"
  | "DISPATCHING"
  | "RECONCILING"
  | "VERIFYING"
  | "COMPENSATING"
  | "DONE";

export type CoordinationDisposition =
  | "NORMAL_FLOW"
  | "BARRIER_WAIT"
  | "MANUAL_REPAIR_QUEUED"
  | "HANDOFF_ESCALATED";

export interface OrthogonalDimensions {
  execution_lifecycle: ExecutionLifecycle;
  effect_knowledge: EffectKnowledge;
  processing_phase: ProcessingPhase;
  coordination_disposition: CoordinationDisposition;
}

export interface CallSession {
  call_id: string;
  workflow_id: string | null;
  media_status: "INITIALIZING" | "ACTIVE" | "ENDED" | "FAILED";
  business_resolution:
    | "IN_PROGRESS"
    | "VERIFIED_COMPLETED"
    | "REPAIR_REQUIRED"
    | "ESCALATED_HANDOFF";
  current_revision: number;
  livekit_room: string;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
}

export type OutcomeVariant =
  | "RESOLVED_VERIFIED"
  | "RESOLVED_REFUSED"
  | "UNRESOLVED_RECOVERING"
  | "HANDOFF_CREATED"
  | "REPAIR_PENDING";

export interface CallSummary {
  call_id: string;
  workflow_id: string;
  outcome_variant: OutcomeVariant;
  headline: string;
  current_revision: number;
  current_state: {
    revision_no: number;
    intent_type: string;
    change_category: string;
    parameters: Record<string, unknown>;
    created_at: string;
  } | null;
  superseded_history: Array<{
    revision_no: number;
    intent_type: string;
    change_category: string;
    parameters: Record<string, unknown>;
    created_at: string;
  }>;
  verification: {
    receipt_id: string | null;
    result: "SATISFIED" | "VIOLATED" | "UNKNOWN";
    evidence_source: string | null;
    observed_resource_version: number | null;
  } | null;
  handoff: {
    handoff_id: string;
    reason: string;
    priority: "STANDARD" | "URGENT";
  } | null;
}

export interface WorkflowEvent {
  id: string;
  sequence: number;
  event_type: string;
  intent_revision: number | null;
  operation_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface OperationAttempt {
  attempt_no: number;
  endpoint_url: string;
  http_status: number;
  latency_ms: number;
  request_payload: Record<string, unknown>;
  response_payload: Record<string, unknown>;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  predicate_key: string;
  query_hash: string;
  source_version: number;
}

export interface VerificationReceipt {
  id: string;
  result: "SATISFIED" | "VIOLATED" | "UNKNOWN";
  intent_revision: number;
  observed_resource_version: number;
  evidence_source: string;
  valid_from: string;
  valid_until: string;
  invalidated_at: string | null;
  evidence_items: EvidenceItem[];
}

export interface Resident {
  id: string;
  name: string;
  phone: string;
  email: string;
  unit_number: string;
  communication_preference: string;
  created_at: string;
}

export interface ResidentDetail extends Resident {
  access_instructions: string;
  tickets: Array<{
    id: string;
    category: string;
    priority: string;
    title: string;
    status: string;
  }>;
  appointments: Array<{
    id: string;
    slot_start: string;
    slot_end: string;
    status: string;
    iana_timezone: string;
    lock_version: number;
  }>;
  notes: Array<{
    id: string;
    category: string;
    provenance: string;
    content: string;
    created_at: string;
  }>;
}

export interface Appointment {
  id: string;
  resident_id: string;
  resident_name: string;
  unit_number: string;
  slot_start: string;
  slot_end: string;
  iana_timezone: string;
  status: "HELD" | "CONFIRMED" | "CANCELLED" | "COMPLETED";
  lock_version: number;
  created_at: string;
}

export interface AppointmentDetail extends Appointment {
  ticket_id: string;
  contractor_id: string;
  effect_ledger: Array<{
    id: string;
    operation_id: string | null;
    effect_action: string;
    target_type: string;
    created_at: string;
  }>;
}

export interface MaintenanceTicket {
  id: string;
  resident_id: string;
  category: string;
  priority: string;
  title: string;
  description: string;
  status: string;
  lock_version: number;
  created_at: string;
}

export interface ResidentNote {
  id: string;
  resident_id: string;
  category: string;
  provenance: string;
  content: string;
  utterance_span: string | null;
  superseded_at: string | null;
  created_at: string;
}

export interface Handoff {
  id: string;
  workflow_id: string;
  reason: string;
  priority: "STANDARD" | "URGENT";
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  created_at: string;
}

export interface EvaluationRun {
  id: string;
  system_arm: string;
  seed: number;
  status: string;
  git_commit: string;
  manifest_hash: string;
  created_at: string;
}

export interface EvaluationRunDetail extends EvaluationRun {
  metrics: Array<{
    metric_name: string;
    value: number;
  }>;
}

export interface ProblemDetails {
  status: number;
  type: string;
  title: string;
  detail: string;
  instance: string;
  trace_id: string;
  expected_version?: number;
  current_version?: number;
  expected_revision?: number;
  current_revision?: number;
}
