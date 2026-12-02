import type {
  PublicConfig,
  CallSession,
  CallSummary,
  WorkflowEvent,
  OperationAttempt,
  VerificationReceipt,
  Resident,
  ResidentDetail,
  Appointment,
  AppointmentDetail,
  MaintenanceTicket,
  ResidentNote,
  Handoff,
  EvaluationRun,
  EvaluationRunDetail,
  ProblemDetails,
} from "./types";
import {
  PublicConfigSchema,
  CallSessionSchema,
  CallSummarySchema,
  WorkflowEventSchema,
  OperationAttemptSchema,
  VerificationReceiptSchema,
  ResidentSchema,
  ResidentDetailSchema,
  AppointmentSchema,
  AppointmentDetailSchema,
  MaintenanceTicketSchema,
  ResidentNoteSchema,
  HandoffSchema,
  EvaluationRunSchema,
  EvaluationRunDetailSchema,
  ProblemDetailsSchema,
} from "./schemas";
import { z } from "zod";

export class ApiConflictError extends Error {
  public problem: ProblemDetails;

  constructor(problem: ProblemDetails) {
    super(problem.detail || problem.title);
    this.name = "ApiConflictError";
    this.problem = problem;
  }
}

export class ApiError extends Error {
  public problem?: ProblemDetails;
  public status: number;

  constructor(status: number, message: string, problem?: ProblemDetails) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

const API_BASE =
  typeof window !== "undefined" && process.env.NEXT_PUBLIC_API_URL
    ? process.env.NEXT_PUBLIC_API_URL
    : "http://localhost:8000";

async function request<T>(
  path: string,
  options: RequestInit = {},
  schema?: z.ZodType<T>
): Promise<T> {
  const url = `${API_BASE}${path}`;
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(url, { ...options, headers });

  if (!res.ok) {
    let problem: ProblemDetails | undefined;
    try {
      const data = await res.json();
      const parsed = ProblemDetailsSchema.safeParse(data);
      if (parsed.success) {
        problem = parsed.data;
      } else if (data && (data.type || data.title || data.status)) {
        problem = data as ProblemDetails;
      }
    } catch {
      // not JSON
    }

    if (res.status === 409 && problem) {
      throw new ApiConflictError(problem);
    }

    throw new ApiError(
      res.status,
      problem?.detail || problem?.title || `HTTP error ${res.status}`,
      problem
    );
  }

  if (res.status === 204) {
    return {} as T;
  }

  const json = await res.json();
  if (schema) {
    const parseResult = schema.safeParse(json);
    if (!parseResult.success) {
      console.warn(`[API validation warning] ${path}:`, parseResult.error);
    }
  }
  return json as T;
}

export const api = {
  // Config
  getPublicConfig: () =>
    request<PublicConfig>("/v1/public/config", {}, PublicConfigSchema),

  // Calls
  createCall: (payload: {
    actor_id: string;
    resident_id: string;
    property_id?: string;
    livekit_room?: string;
  }) =>
    request<{ call_id: string; workflow_id: string; livekit_room: string; status: string }>(
      "/v1/calls",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  listCalls: () =>
    request<CallSession[]>("/v1/calls", {}, z.array(CallSessionSchema)),
  getCallSummary: (callId: string) =>
    request<CallSummary>(`/v1/calls/${callId}/summary`, {}, CallSummarySchema),
  postPlaybackEvent: (
    callId: string,
    event: {
      event_id?: string;
      audio_segment_id: string;
      event_type: "QUEUED" | "STARTED" | "PARTLY_PLAYED" | "COMPLETED" | "INTERRUPTED";
      played_ms: number;
      frame_index?: number;
      word_index?: number;
    }
  ) =>
    request<{ status: string; event_id: string }>(`/v1/calls/${callId}/playback-events`, {
      method: "POST",
      body: JSON.stringify(event),
    }),

  // Workflows & Operations
  getWorkflowEvents: (workflowId: string) =>
    request<WorkflowEvent[]>(`/v1/workflows/${workflowId}/events`, {}, z.array(WorkflowEventSchema)),
  getOperationAttempts: (operationId: string) =>
    request<OperationAttempt[]>(`/v1/operations/${operationId}/attempts`, {}, z.array(OperationAttemptSchema)),
  getOperationReceipt: (operationId: string) =>
    request<VerificationReceipt | null>(`/v1/operations/${operationId}/receipt`, {}, VerificationReceiptSchema.nullable()),

  // Residents
  listResidents: () =>
    request<Resident[]>("/v1/residents", {}, z.array(ResidentSchema)),
  getResidentDetail: (residentId: string) =>
    request<ResidentDetail>(`/v1/residents/${residentId}`, {}, ResidentDetailSchema),

  // Appointments
  listAppointments: (status?: string) =>
    request<Appointment[]>(
      status ? `/v1/appointments?status=${status}` : "/v1/appointments",
      {},
      z.array(AppointmentSchema)
    ),
  getAppointmentDetail: (appointmentId: string) =>
    request<AppointmentDetail>(`/v1/appointments/${appointmentId}`, {}, AppointmentDetailSchema),
  rescheduleAppointment: (
    appointmentId: string,
    payload: {
      expected_resource_version: number;
      new_slot_start: string;
      new_slot_end: string;
    }
  ) =>
    request<{ id: string; slot_start: string; slot_end: string; status: string; lock_version: number }>(
      `/v1/appointments/${appointmentId}/reschedule`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  cancelAppointment: (
    appointmentId: string,
    payload: { expected_resource_version: number }
  ) =>
    request<{ id: string; status: string; lock_version: number }>(
      `/v1/appointments/${appointmentId}/cancel`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  // Maintenance Tickets
  listMaintenanceTickets: () =>
    request<MaintenanceTicket[]>("/v1/maintenance-tickets", {}, z.array(MaintenanceTicketSchema)),

  // Notes
  listNotes: (residentId?: string) =>
    request<ResidentNote[]>(
      residentId ? `/v1/notes?resident_id=${residentId}` : "/v1/notes",
      {},
      z.array(ResidentNoteSchema)
    ),
  createNote: (payload: {
    resident_id: string;
    category: string;
    provenance: string;
    content: string;
    utterance_span?: string;
  }) =>
    request<ResidentNote>("/v1/notes", {
      method: "POST",
      body: JSON.stringify(payload),
    }, ResidentNoteSchema),

  // Handoffs
  acknowledgeHandoff: (handoffId: string) =>
    request<{ id: string; status: string }>(`/v1/handoffs/${handoffId}/acknowledge`, {
      method: "POST",
    }),
  resolveHandoff: (handoffId: string, notes?: string) =>
    request<{ id: string; status: string }>(`/v1/handoffs/${handoffId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),

  // Evaluations
  listEvaluationRuns: () =>
    request<EvaluationRun[]>("/v1/evaluation/runs", {}, z.array(EvaluationRunSchema)),
  createEvaluationRun: (payload: { system_arm: string; seed?: number; manifest_hash?: string }) =>
    request<EvaluationRun>("/v1/evaluation/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }, EvaluationRunSchema),
  getEvaluationRunDetail: (runId: string) =>
    request<EvaluationRunDetail>(`/v1/evaluation/runs/${runId}`, {}, EvaluationRunDetailSchema),
};
