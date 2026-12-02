import { z } from "zod";

export const PublicConfigSchema = z.object({
  system_name: z.string(),
  domain: z.string(),
  database: z.string(),
  experiment_mode: z.boolean(),
  default_timezone: z.string(),
  seeds: z.object({
    default_actor_id: z.string().nullable(),
    default_resident_id: z.string().nullable(),
    default_property_id: z.string().nullable(),
  }),
});

export const CallSessionSchema = z.object({
  call_id: z.string(),
  workflow_id: z.string().nullable(),
  media_status: z.enum(["INITIALIZING", "ACTIVE", "ENDED", "FAILED"]),
  business_resolution: z.enum([
    "IN_PROGRESS",
    "VERIFIED_COMPLETED",
    "REPAIR_REQUIRED",
    "ESCALATED_HANDOFF",
  ]),
  current_revision: z.number(),
  livekit_room: z.string(),
  started_at: z.string().nullable(),
  ended_at: z.string().nullable(),
  created_at: z.string(),
});

export const CallSummarySchema = z.object({
  call_id: z.string(),
  workflow_id: z.string(),
  outcome_variant: z.enum([
    "RESOLVED_VERIFIED",
    "RESOLVED_REFUSED",
    "UNRESOLVED_RECOVERING",
    "HANDOFF_CREATED",
    "REPAIR_PENDING",
  ]),
  headline: z.string(),
  current_revision: z.number(),
  current_state: z
    .object({
      revision_no: z.number(),
      intent_type: z.string(),
      change_category: z.string(),
      parameters: z.record(z.string(), z.unknown()),
      created_at: z.string(),
    })
    .nullable(),
  superseded_history: z.array(
    z.object({
      revision_no: z.number(),
      intent_type: z.string(),
      change_category: z.string(),
      parameters: z.record(z.string(), z.unknown()),
      created_at: z.string(),
    })
  ),
  verification: z
    .object({
      receipt_id: z.string().nullable(),
      result: z.enum(["SATISFIED", "VIOLATED", "UNKNOWN"]),
      evidence_source: z.string().nullable(),
      observed_resource_version: z.number().nullable(),
    })
    .nullable(),
  handoff: z
    .object({
      handoff_id: z.string(),
      reason: z.string(),
      priority: z.enum(["STANDARD", "URGENT"]),
    })
    .nullable(),
});

export const WorkflowEventSchema = z.object({
  id: z.string(),
  sequence: z.number(),
  event_type: z.string(),
  intent_revision: z.number().nullable(),
  operation_id: z.string().nullable(),
  payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
});

export const OperationAttemptSchema = z.object({
  attempt_no: z.number(),
  endpoint_url: z.string(),
  http_status: z.number(),
  latency_ms: z.number(),
  request_payload: z.record(z.string(), z.unknown()),
  response_payload: z.record(z.string(), z.unknown()),
  created_at: z.string(),
});

export const EvidenceItemSchema = z.object({
  id: z.string(),
  predicate_key: z.string(),
  query_hash: z.string(),
  source_version: z.number(),
});

export const VerificationReceiptSchema = z.object({
  id: z.string(),
  result: z.enum(["SATISFIED", "VIOLATED", "UNKNOWN"]),
  intent_revision: z.number(),
  observed_resource_version: z.number(),
  evidence_source: z.string(),
  valid_from: z.string(),
  valid_until: z.string(),
  invalidated_at: z.string().nullable(),
  evidence_items: z.array(EvidenceItemSchema),
});

export const ResidentSchema = z.object({
  id: z.string(),
  name: z.string(),
  phone: z.string(),
  email: z.string(),
  unit_number: z.string(),
  communication_preference: z.string(),
  created_at: z.string(),
});

export const ResidentDetailSchema = ResidentSchema.extend({
  access_instructions: z.string(),
  tickets: z.array(
    z.object({
      id: z.string(),
      category: z.string(),
      priority: z.string(),
      title: z.string(),
      status: z.string(),
    })
  ),
  appointments: z.array(
    z.object({
      id: z.string(),
      slot_start: z.string(),
      slot_end: z.string(),
      status: z.string(),
      iana_timezone: z.string(),
      lock_version: z.number(),
    })
  ),
  notes: z.array(
    z.object({
      id: z.string(),
      category: z.string(),
      provenance: z.string(),
      content: z.string(),
      created_at: z.string(),
    })
  ),
});

export const AppointmentSchema = z.object({
  id: z.string(),
  resident_id: z.string(),
  resident_name: z.string(),
  unit_number: z.string(),
  slot_start: z.string(),
  slot_end: z.string(),
  iana_timezone: z.string(),
  status: z.enum(["HELD", "CONFIRMED", "CANCELLED", "COMPLETED"]),
  lock_version: z.number(),
  created_at: z.string(),
});

export const AppointmentDetailSchema = AppointmentSchema.extend({
  ticket_id: z.string(),
  contractor_id: z.string(),
  effect_ledger: z.array(
    z.object({
      id: z.string(),
      operation_id: z.string().nullable(),
      effect_action: z.string(),
      target_type: z.string(),
      created_at: z.string(),
    })
  ),
});

export const MaintenanceTicketSchema = z.object({
  id: z.string(),
  resident_id: z.string(),
  category: z.string(),
  priority: z.string(),
  title: z.string(),
  description: z.string(),
  status: z.string(),
  lock_version: z.number(),
  created_at: z.string(),
});

export const ResidentNoteSchema = z.object({
  id: z.string(),
  resident_id: z.string(),
  category: z.string(),
  provenance: z.string(),
  content: z.string(),
  utterance_span: z.string().nullable(),
  superseded_at: z.string().nullable(),
  created_at: z.string(),
});

export const HandoffSchema = z.object({
  id: z.string(),
  workflow_id: z.string(),
  reason: z.string(),
  priority: z.enum(["STANDARD", "URGENT"]),
  status: z.enum(["OPEN", "ACKNOWLEDGED", "RESOLVED"]),
  created_at: z.string(),
});

export const EvaluationRunSchema = z.object({
  id: z.string(),
  system_arm: z.string(),
  seed: z.number(),
  status: z.string(),
  git_commit: z.string(),
  manifest_hash: z.string(),
  created_at: z.string(),
});

export const EvaluationRunDetailSchema = EvaluationRunSchema.extend({
  metrics: z.array(
    z.object({
      metric_name: z.string(),
      value: z.number(),
    })
  ),
});

export const ProblemDetailsSchema = z.object({
  type: z.string(),
  title: z.string(),
  status: z.number(),
  detail: z.string(),
  instance: z.string(),
  trace_id: z.string(),
  expected_version: z.number().optional(),
  current_version: z.number().optional(),
  expected_revision: z.number().optional(),
  current_revision: z.number().optional(),
});
