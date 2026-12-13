import type {
  CallLanguage,
  CallRecord,
  DatePresetKey,
  DateRangeSelection,
  EvaluationRun,
  MiraTab,
  VerificationOutcome,
} from '../types/mira';
import { getKarachiMinutesAfterMidnight, TODAY_ISO } from '../data/calendarData';

export type CallSortField = 'time' | 'duration' | 'status';
export type SortDirection = 'asc' | 'desc';
export type CallPeriodFilter = 'today' | 'weekly' | 'monthly';

export interface CallFilterOptions {
  search: string;
  status: 'all' | VerificationOutcome;
  language: 'all' | CallLanguage;
  sortField: CallSortField;
  sortDirection: SortDirection;
}

export interface ReceptionistCallInfo {
  slotPrimary: string;
  slotDetail: string;
  deskStatusLabel:
    | 'Confirmed'
    | 'Rescheduled'
    | 'Cancelled'
    | 'Needs callback'
    | 'In progress'
    | 'Outcome unknown';
  tone: 'verified' | 'recovered' | 'cancelled' | 'failed' | 'pending' | 'unknown';
}

export function mergeCallRecords(
  demoCalls: CallRecord[],
  liveCalls: CallRecord[]
): CallRecord[] {
  const byId = new Map<string, CallRecord>();
  for (const call of demoCalls) byId.set(call.id, { ...call, source: 'demo' });
  for (const call of liveCalls) byId.set(call.id, { ...call, source: 'live' });
  return [...byId.values()].sort(
    (left, right) =>
      right.calendarDateIso.localeCompare(left.calendarDateIso) ||
      right.sortTimestamp - left.sortTimestamp
  );
}

function formatShortSlot(slotAssigned?: string): { shortSlot: string; dateNote: string } {
  if (!slotAssigned) {
    return { shortSlot: 'No slot booked', dateNote: 'Desk follow-up' };
  }
  const withoutParen = slotAssigned.replace(/\s*\([^)]*\)\s*$/, '').trim();
  const parts = withoutParen.split('·').map((s) => s.trim());
  if (parts.length >= 2) {
    const dayShort = parts[0].split(/\s+/)[0] ?? parts[0];
    return {
      shortSlot: `${dayShort} ${parts[1]}`,
      dateNote: parts[0],
    };
  }
  return { shortSlot: withoutParen, dateNote: 'Clinic schedule' };
}

export function getReceptionistCallInfo(call: CallRecord): ReceptionistCallInfo {
  const { shortSlot, dateNote } = formatShortSlot(call.slotAssigned);
  const intentLower = call.intent.toLowerCase();
  const slotLower = (call.slotAssigned ?? '').toLowerCase();
  const outcomeLower = call.outcomeSummary.toLowerCase();

  if (call.verifiedStatus === 'pending') {
    return {
      slotPrimary: 'Awaiting outcome',
      slotDetail: 'Call in progress · no verified appointment yet',
      deskStatusLabel: 'In progress',
      tone: 'pending',
    };
  }

  if (call.verifiedStatus === 'unknown') {
    return {
      slotPrimary: 'Outcome unknown',
      slotDetail: 'No current applicable verification receipt',
      deskStatusLabel: 'Outcome unknown',
      tone: 'unknown',
    };
  }

  if (call.verifiedStatus === 'failed') {
    const detail = call.slotAssigned
      ? `${shortSlot} overlap`
      : intentLower.includes('lab')
        ? 'Mon 8:00 AM lab pending'
        : 'Front-desk follow-up';
    return {
      slotPrimary: 'Callback needed',
      slotDetail: detail,
      deskStatusLabel: 'Needs callback',
      tone: 'failed',
    };
  }

  if (intentLower.includes('cancel') || slotLower.includes('cancel')) {
    return {
      slotPrimary: call.slotAssigned ? shortSlot : 'Slot freed',
      slotDetail: 'Cancelled · Slot open',
      deskStatusLabel: 'Cancelled',
      tone: 'cancelled',
    };
  }

  if (call.verifiedStatus === 'recovered') {
    const detail = outcomeLower.includes('11:00 am')
      ? 'Moved from 11:00 AM'
      : outcomeLower.includes('vaccine')
        ? 'Lot VAC-882 linked'
        : `${dateNote} · Alt slot`;
    return {
      slotPrimary: shortSlot,
      slotDetail: detail,
      deskStatusLabel: 'Rescheduled',
      tone: 'recovered',
    };
  }

  return {
    slotPrimary: shortSlot,
    slotDetail: `${dateNote} · Booked`,
    deskStatusLabel: 'Confirmed',
    tone: 'verified',
  };
}

function shiftIsoDateDays(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

export function filterCallsByPeriod(
  calls: CallRecord[],
  period: CallPeriodFilter,
  anchorIso = TODAY_ISO
): CallRecord[] {
  if (period === 'today') {
    return calls.filter((c) => c.calendarDateIso === anchorIso);
  }
  const daysBack = period === 'weekly' ? 6 : 29;
  const startIso = shiftIsoDateDays(anchorIso, -daysBack);
  return calls.filter(
    (c) => c.calendarDateIso >= startIso && c.calendarDateIso <= anchorIso
  );
}

export function periodToDatePreset(
  period: CallPeriodFilter
): Exclude<DatePresetKey, 'custom'> {
  if (period === 'today') return '1d';
  if (period === 'weekly') return '7d';
  return '30d';
}

export function resolvePeriodFromDateSelection(
  selection: DateRangeSelection,
  anchorIso = TODAY_ISO
): CallPeriodFilter | 'custom' {
  if (selection.preset === '1d' && selection.startIso === anchorIso && selection.endIso === anchorIso) {
    return 'today';
  }
  if (
    selection.preset === '7d' &&
    selection.startIso === shiftIsoDateDays(anchorIso, -6) &&
    selection.endIso === anchorIso
  ) {
    return 'weekly';
  }
  if (
    selection.preset === '30d' &&
    selection.startIso === shiftIsoDateDays(anchorIso, -29) &&
    selection.endIso === anchorIso
  ) {
    return 'monthly';
  }
  return 'custom';
}

export function filterCallsForDateSelection(
  calls: CallRecord[],
  selection: DateRangeSelection,
  anchorIso = TODAY_ISO
): CallRecord[] {
  const resolved = resolvePeriodFromDateSelection(selection, anchorIso);
  if (resolved !== 'custom') {
    return filterCallsByPeriod(calls, resolved, anchorIso);
  }
  return calls.filter(
    (c) => c.calendarDateIso >= selection.startIso && c.calendarDateIso <= selection.endIso
  );
}

export function computeCallPeriodCounts(
  calls: CallRecord[],
  anchorIso = TODAY_ISO
): { today: number; weekly: number; monthly: number } {
  return {
    today: filterCallsByPeriod(calls, 'today', anchorIso).length,
    weekly: filterCallsByPeriod(calls, 'weekly', anchorIso).length,
    monthly: filterCallsByPeriod(calls, 'monthly', anchorIso).length,
  };
}

export function computeReceptionistStats(calls: CallRecord[]): {
  total: number;
  confirmed: number;
  rescheduled: number;
  cancelled: number;
  needsCallback: number;
  inProgress: number;
  outcomeUnknown: number;
} {
  let confirmed = 0;
  let rescheduled = 0;
  let cancelled = 0;
  let needsCallback = 0;
  let inProgress = 0;
  let outcomeUnknown = 0;

  for (const c of calls) {
    const info = getReceptionistCallInfo(c);
    if (info.tone === 'verified') confirmed += 1;
    else if (info.tone === 'recovered') rescheduled += 1;
    else if (info.tone === 'cancelled') cancelled += 1;
    else if (info.tone === 'failed') needsCallback += 1;
    else if (info.tone === 'pending') inProgress += 1;
    else outcomeUnknown += 1;
  }

  return {
    total: calls.length,
    confirmed,
    rescheduled,
    cancelled,
    needsCallback,
    inProgress,
    outcomeUnknown,
  };
}

export function parseTimeLabelMinutes(timeLabel: string): number | null {
  const match = timeLabel.trim().match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
  if (!match) return null;
  let hour = Number(match[1]);
  const minute = Number(match[2]);
  const meridiem = match[3].toUpperCase();
  if (meridiem === 'AM' && hour === 12) hour = 0;
  if (meridiem === 'PM' && hour !== 12) hour += 12;
  return hour * 60 + minute;
}

export function formatCallRecencyLabel(
  call: Pick<CallRecord, 'calendarDateIso' | 'timeLabel' | 'callDateLabel'>,
  anchorIso = TODAY_ISO,
  anchorMinutes = getKarachiMinutesAfterMidnight()
): string {
  if (call.calendarDateIso === anchorIso) {
    const callMinutes = parseTimeLabelMinutes(call.timeLabel);
    if (callMinutes !== null) {
      const diff = anchorMinutes - callMinutes;
      if (diff >= 0 && diff < 60) {
        return diff <= 1 ? 'Today · Just now' : `Today · ${diff}m ago`;
      }
      if (diff >= 60) {
        return `Today · ${Math.floor(diff / 60)}h ago`;
      }
    }
    return 'Today';
  }
  return call.callDateLabel.replace(/,\s*\d{4}$/, '');
}

export function formatCallWeekdayDateLabel(
  call: Pick<CallRecord, 'calendarDateIso' | 'timeLabel' | 'callDayLabel' | 'callDateLabel'>,
  anchorIso = TODAY_ISO,
  anchorMinutes = getKarachiMinutesAfterMidnight()
): string {
  if (call.calendarDateIso === anchorIso) {
    return formatCallRecencyLabel(call, anchorIso, anchorMinutes);
  }
  const shortDay = call.callDayLabel.slice(0, 3);
  const shortDate = call.callDateLabel.replace(/,\s*\d{4}$/, '');
  return `${shortDay}, ${shortDate}`;
}

export function getMostRecentCallId(calls: CallRecord[]): string | null {
  if (calls.length === 0) return null;
  let latest = calls[0];
  for (let i = 1; i < calls.length; i += 1) {
    const candidate = calls[i];
    const dateCmp = candidate.calendarDateIso.localeCompare(latest.calendarDateIso);
    if (dateCmp > 0 || (dateCmp === 0 && candidate.sortTimestamp > latest.sortTimestamp)) {
      latest = candidate;
    }
  }
  return latest.id;
}

export function filterAndSortCalls(
  calls: CallRecord[],
  options: CallFilterOptions
): CallRecord[] {
  const q = options.search.trim().toLowerCase();

  const filtered = calls.filter((call) => {
    if (options.status !== 'all' && call.verifiedStatus !== options.status) {
      return false;
    }
    if (options.language !== 'all' && call.language !== options.language) {
      return false;
    }
    if (!q) {
      return true;
    }
    const receptionist = getReceptionistCallInfo(call);
    const haystack = [
      call.id,
      call.callerName,
      call.phoneNumber,
      call.intent,
      call.clinicDoctor,
      call.verifiedLabel,
      call.language,
      call.finalState,
      call.slotAssigned ?? '',
      receptionist.slotPrimary,
      receptionist.slotDetail,
      receptionist.deskStatusLabel,
    ]
      .join(' ')
      .toLowerCase();

    return haystack.includes(q);
  });

  const statusRank: Record<VerificationOutcome, number> = {
    failed: 0,
    recovered: 1,
    unknown: 2,
    pending: 3,
    verified: 4,
  };

  return [...filtered].sort((a, b) => {
    let cmp = 0;
    if (options.sortField === 'time') {
      cmp = a.calendarDateIso.localeCompare(b.calendarDateIso);
      if (cmp === 0) {
        cmp = a.sortTimestamp - b.sortTimestamp;
      }
    } else if (options.sortField === 'duration') {
      if (a.durationSec === null) return b.durationSec === null ? 0 : 1;
      if (b.durationSec === null) return -1;
      cmp = a.durationSec - b.durationSec;
    } else if (options.sortField === 'status') {
      cmp = statusRank[a.verifiedStatus] - statusRank[b.verifiedStatus];
    }
    return options.sortDirection === 'asc' ? cmp : -cmp;
  });
}

export function computeLanguageDistribution(calls: CallRecord[]): {
  urduCount: number;
  englishCount: number;
  bilingualCount: number;
  unknownCount: number;
  urduSharePct: number;
  englishSharePct: number;
  bilingualSharePct: number;
  unknownSharePct: number;
} {
  if (calls.length === 0) {
    return {
      urduCount: 0,
      englishCount: 0,
      bilingualCount: 0,
      unknownCount: 0,
      urduSharePct: 0,
      englishSharePct: 0,
      bilingualSharePct: 0,
      unknownSharePct: 0,
    };
  }
  let urduCount = 0;
  let englishCount = 0;
  let bilingualCount = 0;
  let unknownCount = 0;

  for (const c of calls) {
    if (c.language === 'Urdu') urduCount += 1;
    else if (c.language === 'English') englishCount += 1;
    else if (c.language === 'Bilingual') bilingualCount += 1;
    else unknownCount += 1;
  }

  const languageCounts = [urduCount, englishCount, bilingualCount, unknownCount];
  const languageShares = languageCounts.map((count) =>
    Math.round((count / calls.length) * 100)
  );
  const largestLanguage = languageCounts.indexOf(Math.max(...languageCounts));
  languageShares[largestLanguage] =
    100 -
    languageShares.reduce(
      (sum, share, index) => sum + (index === largestLanguage ? 0 : share),
      0
    );
  const [
    urduSharePct,
    englishSharePct,
    bilingualSharePct,
    unknownSharePct,
  ] = languageShares;

  return {
    urduCount,
    englishCount,
    bilingualCount,
    unknownCount,
    urduSharePct,
    englishSharePct,
    bilingualSharePct,
    unknownSharePct,
  };
}

export interface CommandActionResult {
  answer: string;
  targetTab?: MiraTab;
  targetCallId?: string;
  applyStatusFilter?: 'all' | VerificationOutcome;
  applyLanguageFilter?: 'all' | CallLanguage;
}

export function interpretCommandQuery(
  rawQuery: string,
  calls: CallRecord[]
): CommandActionResult {
  const q = rawQuery.trim().toLowerCase();

  if (!q) {
    return {
      answer:
        'Ask about failed verifications, recovered bookings, Urdu call share, or enter a call ID like CALL-8492.',
    };
  }

  const matchedCall = calls.find((c) => c.id.toLowerCase() === q || q.includes(c.id.toLowerCase()));
  if (matchedCall) {
    return {
      answer: `Opening ${matchedCall.id} (${matchedCall.verifiedLabel} · ${matchedCall.language}).`,
      targetTab: 'call-detail',
      targetCallId: matchedCall.id,
    };
  }

  if (
    q.includes('analytic') ||
    q.includes('metric') ||
    q.includes('utiliz') ||
    q.includes('latency') ||
    q.includes('eval') ||
    q.includes('performance')
  ) {
    return {
      answer:
        'Opening Analytics: view call resolution trends, hourly clinic slot load, language share, and doctor verification performance.',
      targetTab: 'analytics',
    };
  }

  if (q.includes('live') || q.includes('active')) {
    return {
      answer: 'Opening Live Calls to inspect active sessions and real-time state traces.',
      targetTab: 'live-calls',
    };
  }

  if (q.includes('recent') || q.includes('all calls')) {
    return {
      answer: `Opening All calls (${calls.length} clinic call records).`,
      targetTab: 'recent-calls',
    };
  }

  if (q.includes('fail') || q.includes('false') || q.includes('error') || q.includes('callback')) {
    const failedCalls = calls.filter((c) => c.verifiedStatus === 'failed');
    return {
      answer: `Found ${failedCalls.length} flagged callback or verification escalation records. Opened All calls filtered to Callback.`,
      targetTab: 'recent-calls',
      applyStatusFilter: 'failed',
    };
  }

  if (q.includes('recover') || q.includes('retry') || q.includes('stale')) {
    const recoveredCalls = calls.filter((c) => c.verifiedStatus === 'recovered');
    return {
      answer: `${recoveredCalls.length} bookings required automatic slot recovery after Verify caught a conflict.`,
      targetTab: 'recent-calls',
      applyStatusFilter: 'recovered',
    };
  }

  if (q.includes('urdu') || q.includes('long name') || q.includes('rtl')) {
    return {
      answer:
        'Urdu calls represent 58% of total volume today. Opened All calls filtered to Urdu sessions.',
      targetTab: 'recent-calls',
      applyLanguageFilter: 'Urdu',
    };
  }

  if (q.includes('reset') || q.includes('all')) {
    return {
      answer: 'Cleared active filters and restored all recent call traces.',
      targetTab: 'recent-calls',
      applyStatusFilter: 'all',
      applyLanguageFilter: 'all',
    };
  }

  const verifiedCount = calls.filter((c) => c.verifiedStatus === 'verified').length;
  const recoveredCount = calls.filter((c) => c.verifiedStatus === 'recovered').length;
  const failedCount = calls.filter((c) => c.verifiedStatus === 'failed').length;
  const pendingCount = calls.filter((c) => c.verifiedStatus === 'pending').length;
  const unknownCount = calls.filter((c) => c.verifiedStatus === 'unknown').length;
  return {
    answer: `Showing ${calls.length} recent traces: ${verifiedCount} verified, ${recoveredCount} recovered, ${failedCount} failures, ${pendingCount} in progress, and ${unknownCount} with unknown outcomes.`,
  };
}

export interface EvaluationAggregates {
  totalRuns: number;
  totalCallsTested: number;
  miraAvgFalseRatePct: number;
  baselineAvgFalseRatePct: number;
  relativeReductionPct: number;
  totalMiraRecoveries: number;
  totalBaselineFalseCount: number;
  totalMiraFalseCount: number;
  medianLatencyDeltaMs: number;
}

export function calculateEvaluationAggregates(
  runs: EvaluationRun[]
): EvaluationAggregates {
  if (runs.length === 0) {
    return {
      totalRuns: 0,
      totalCallsTested: 0,
      miraAvgFalseRatePct: 0,
      baselineAvgFalseRatePct: 0,
      relativeReductionPct: 0,
      totalMiraRecoveries: 0,
      totalBaselineFalseCount: 0,
      totalMiraFalseCount: 0,
      medianLatencyDeltaMs: 0,
    };
  }

  const totalRuns = runs.length;
  const totalCallsTested = runs.reduce((sum, r) => sum + r.callsPerSystem * 2, 0);
  const totalCallsPerSystem = runs.reduce((sum, r) => sum + r.callsPerSystem, 0);
  const totalMiraFalseCount = runs.reduce((sum, r) => sum + r.miraFalseCount, 0);
  const totalBaselineFalseCount = runs.reduce((sum, r) => sum + r.baselineFalseCount, 0);
  const totalMiraRecoveries = runs.reduce((sum, r) => sum + r.miraRecoveries, 0);

  const miraAvgFalseRatePct = Number(
    ((totalMiraFalseCount / totalCallsPerSystem) * 100).toFixed(1)
  );
  const baselineAvgFalseRatePct = Number(
    ((totalBaselineFalseCount / totalCallsPerSystem) * 100).toFixed(1)
  );
  const relativeReductionPct =
    baselineAvgFalseRatePct > 0
      ? Number(
          (
            ((baselineAvgFalseRatePct - miraAvgFalseRatePct) /
              baselineAvgFalseRatePct) *
            100
          ).toFixed(1)
        )
      : 0;

  const sortedLatencies = [...runs]
    .map((r) => r.medianLatencyDeltaMs)
    .sort((a, b) => a - b);
  const mid = Math.floor(sortedLatencies.length / 2);
  const medianLatencyDeltaMs =
    sortedLatencies.length % 2 === 0
      ? Math.round((sortedLatencies[mid - 1] + sortedLatencies[mid]) / 2)
      : sortedLatencies[mid];

  return {
    totalRuns,
    totalCallsTested,
    miraAvgFalseRatePct,
    baselineAvgFalseRatePct,
    relativeReductionPct,
    totalMiraRecoveries,
    totalBaselineFalseCount,
    totalMiraFalseCount,
    medianLatencyDeltaMs,
  };
}

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.max(0, seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function getPlainStageNote(
  step: { stage: string; status: string; summary: string; clinicNote?: string },
  call: { callerName: string; clinicDoctor: string; slotAssigned?: string }
): string {
  if (step.clinicNote) {
    return step.clinicNote;
  }

  if (step.stage === 'Verify') {
    if (step.status === 'verified') {
      return `Confirmed ${call.clinicDoctor}'s schedule saved ${call.slotAssigned ?? 'the requested appointment'} for ${call.callerName}.`;
    }
    if (step.status === 'failed') {
      return `Schedule check caught a conflict before confirming, so MIRA held back spoken confirmation.`;
    }
  }

  if (step.stage === 'Recover') {
    if (step.status === 'skipped') {
      return 'No backup step needed — the first appointment slot confirmed cleanly.';
    }
    if (step.status === 'failed') {
      return `Escalated to the reception desk so staff can call ${call.callerName} back directly.`;
    }
  }

  return step.summary;
}

export interface PaginationMeta {
  currentPage: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
  startIndex: number;
  endIndex: number;
  rangeStart: number;
  rangeEnd: number;
  hasPrev: boolean;
  hasNext: boolean;
  pageNumbers: Array<number | 'ellipsis'>;
}

export function computePagination(
  totalItems: number,
  requestedPage: number,
  pageSize: number
): PaginationMeta {
  const safeSize = Math.max(1, Math.floor(pageSize));
  const safeTotal = Math.max(0, Math.floor(totalItems));
  const totalPages = Math.max(1, Math.ceil(safeTotal / safeSize));
  const currentPage = Math.min(Math.max(1, Math.floor(requestedPage)), totalPages);
  const startIndex = (currentPage - 1) * safeSize;
  const endIndex = Math.min(safeTotal, startIndex + safeSize);

  const pageNumbers: Array<number | 'ellipsis'> = [];
  if (totalPages <= 7) {
    for (let p = 1; p <= totalPages; p += 1) {
      pageNumbers.push(p);
    }
  } else {
    pageNumbers.push(1);
    if (currentPage > 3) pageNumbers.push('ellipsis');
    const winStart = Math.max(2, currentPage - 1);
    const winEnd = Math.min(totalPages - 1, currentPage + 1);
    for (let p = winStart; p <= winEnd; p += 1) {
      pageNumbers.push(p);
    }
    if (currentPage < totalPages - 2) pageNumbers.push('ellipsis');
    pageNumbers.push(totalPages);
  }

  return {
    currentPage,
    pageSize: safeSize,
    totalItems: safeTotal,
    totalPages,
    startIndex,
    endIndex,
    rangeStart: safeTotal === 0 ? 0 : startIndex + 1,
    rangeEnd: endIndex,
    hasPrev: currentPage > 1,
    hasNext: currentPage < totalPages,
    pageNumbers,
  };
}

export function paginateRecords<T>(
  items: T[],
  requestedPage: number,
  pageSize: number
): { pageItems: T[]; meta: PaginationMeta } {
  const meta = computePagination(items.length, requestedPage, pageSize);
  return {
    pageItems: items.slice(meta.startIndex, meta.endIndex),
    meta,
  };
}

