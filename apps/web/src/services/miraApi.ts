import type {
  CallRecord,
  ClinicTimeSlot,
  LiveSession,
} from '../types/mira';
import type { SlotEditInput } from '../utils/calendarLogic';

export interface DashboardState {
  calls: CallRecord[];
  liveSessions: LiveSession[];
  clinicSlots: ClinicTimeSlot[];
}

export class DashboardApiError extends Error {
  constructor(
    readonly status: number,
    readonly responseBody: string,
    statusText: string,
    path: string
  ) {
    super(
      `MIRA API ${status} ${statusText}: ${responseBody || path}`
    );
    this.name = 'DashboardApiError';
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
    },
  });

  if (!response.ok) {
    const body = await response.text();
    throw new DashboardApiError(
      response.status,
      body,
      response.statusText,
      path
    );
  }

  return (await response.json()) as T;
}

function isDashboardState(value: unknown): value is DashboardState {
  if (typeof value !== 'object' || value === null) return false;
  const state = value as Record<string, unknown>;
  return (
    Array.isArray(state.calls) &&
    Array.isArray(state.liveSessions) &&
    Array.isArray(state.clinicSlots)
  );
}

export async function fetchDashboardState(): Promise<DashboardState> {
  const payload: unknown = await request('/v1/dashboard/state');
  if (!isDashboardState(payload)) {
    throw new Error('MIRA API returned an invalid dashboard state payload.');
  }
  return payload;
}

export function createDashboardSlot(
  slot: ClinicTimeSlot
): Promise<ClinicTimeSlot> {
  return request('/v1/dashboard/slots', {
    method: 'POST',
    body: JSON.stringify(slot),
  });
}

export function updateDashboardSlot(
  slotId: string,
  patch: SlotEditInput
): Promise<ClinicTimeSlot> {
  return request(`/v1/dashboard/slots/${encodeURIComponent(slotId)}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  });
}

export function releaseDashboardSlot(slotId: string): Promise<ClinicTimeSlot> {
  return request(`/v1/dashboard/slots/${encodeURIComponent(slotId)}`, {
    method: 'DELETE',
  });
}
