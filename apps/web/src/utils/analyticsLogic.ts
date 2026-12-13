import type {
  CallLanguage,
  CallRecord,
  ClinicTimeSlot,
  DailyCallVolume,
  DatePresetKey,
  KpiMetric,
} from '../types/mira';

export interface KpiVisualMeta {
  color: string;
  softBg: string;
  trendPoints: number[];
}

const SPARKLINE_SERIES: Record<DatePresetKey, Record<string, number[]>> = {
  '1d': {
    'calls-handled': [6, 9, 8, 12, 11, 15, 14, 18],
    'bookings-confirmed': [4, 6, 7, 9, 8, 11, 10, 14],
    'verified-rate': [98.4, 98.8, 99.0, 99.1, 99.2, 99.4, 99.5, 99.6],
    recoveries: [1, 2, 1, 2, 1, 1, 2, 1],
    'false-confirmations': [1, 0, 0, 1, 0, 0, 0, 0],
  },
  '7d': {
    'calls-handled': [44, 52, 48, 61, 57, 68, 63, 78],
    'bookings-confirmed': [31, 36, 34, 43, 41, 49, 46, 56],
    'verified-rate': [97.8, 98.2, 98.5, 98.7, 99.0, 99.1, 99.2, 99.3],
    recoveries: [6, 5, 7, 4, 6, 5, 3, 4],
    'false-confirmations': [4, 3, 3, 2, 2, 1, 2, 1],
  },
  '30d': {
    'calls-handled': [180, 205, 198, 224, 240, 255, 268, 290],
    'bookings-confirmed': [128, 144, 140, 160, 172, 186, 194, 212],
    'verified-rate': [96.9, 97.4, 97.9, 98.3, 98.6, 98.8, 99.0, 99.1],
    recoveries: [19, 17, 16, 15, 14, 15, 12, 10],
    'false-confirmations': [5, 4, 4, 3, 2, 2, 1, 1],
  },
  custom: {
    'calls-handled': [40, 48, 45, 58, 54, 63, 60, 72],
    'bookings-confirmed': [28, 34, 32, 41, 38, 46, 44, 52],
    'verified-rate': [97.6, 98.0, 98.4, 98.8, 98.9, 99.1, 99.2, 99.3],
    recoveries: [5, 6, 5, 4, 5, 4, 3, 3],
    'false-confirmations': [3, 3, 2, 2, 1, 1, 1, 1],
  },
};

export function getKpiVisualMeta(kpiId: string, preset: DatePresetKey): KpiVisualMeta {
  const seriesMap = SPARKLINE_SERIES[preset] ?? SPARKLINE_SERIES['7d'];
  const trendPoints = seriesMap[kpiId] ?? seriesMap['calls-handled'];

  switch (kpiId) {
    case 'calls-handled':
      return {
        color: '#13A876',
        softBg: 'rgba(19, 168, 118, 0.14)',
        trendPoints,
      };
    case 'bookings-confirmed':
      return {
        color: '#4F8CF6',
        softBg: 'rgba(79, 140, 246, 0.14)',
        trendPoints,
      };
    case 'verified-rate':
      return {
        color: '#137A55',
        softBg: 'rgba(19, 122, 85, 0.14)',
        trendPoints,
      };
    case 'recoveries':
      return {
        color: '#D99535',
        softBg: 'rgba(217, 149, 53, 0.15)',
        trendPoints,
      };
    default:
      return {
        color: '#DC626B',
        softBg: 'rgba(220, 98, 107, 0.15)',
        trendPoints,
      };
  }
}

export function computeLiveOverviewMetrics(
  calls: CallRecord[],
  range: { startIso: string; endIso: string }
): {
  kpis: KpiMetric[];
  dailyVolume: DailyCallVolume[];
  languageStats: {
    urduPct: number;
    englishPct: number;
    bilingualPct: number;
    unknownPct: number;
    gaugeRatePct: number;
    confirmedCount: number;
    attemptCount: number;
  };
} {
  const selected = calls.filter(
    (call) =>
      call.calendarDateIso >= range.startIso &&
      call.calendarDateIso <= range.endIso
  );
  const isCancellation = (call: CallRecord) =>
    call.intent.toLowerCase().includes('cancel') ||
    (call.slotAssigned?.toLowerCase().includes('cancelled') ?? false);
  const confirmedCount = selected.filter(
    (call) =>
      (call.verifiedStatus === 'verified' || call.verifiedStatus === 'recovered') &&
      !isCancellation(call)
  ).length;
  const recoveryCount = selected.filter(
    (call) => call.verifiedStatus === 'recovered'
  ).length;
  const unresolvedCount = selected.filter(
    (call) =>
      call.verifiedStatus === 'pending' || call.verifiedStatus === 'unknown'
  ).length;
  const verifiedRate =
    selected.length > 0 ? (confirmedCount / selected.length) * 100 : 0;
  const daily = new Map<string, DailyCallVolume>();

  for (const call of selected) {
    const item = daily.get(call.calendarDateIso) ?? {
      day: call.calendarDateIso,
      totalCalls: 0,
      verifiedBookings: 0,
      pendingOrFailed: 0,
    };
    item.totalCalls += 1;
    if (
      (call.verifiedStatus === 'verified' || call.verifiedStatus === 'recovered') &&
      !isCancellation(call)
    ) {
      item.verifiedBookings += 1;
    }
    if (
      call.verifiedStatus === 'failed' ||
      call.verifiedStatus === 'pending' ||
      call.verifiedStatus === 'unknown'
    ) {
      item.pendingOrFailed += 1;
    }
    daily.set(call.calendarDateIso, item);
  }

  const dailyVolume = [...daily.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([dateIso, item]) => {
      const date = new Date(`${dateIso}T00:00:00Z`);
      const weekday = new Intl.DateTimeFormat('en', {
        timeZone: 'UTC',
        weekday: 'short',
      }).format(date);
      return {
        ...item,
        day: weekday,
        isWeekend: weekday === 'Sat' || weekday === 'Sun',
      };
    });

  const urduCount = selected.filter((call) => call.language === 'Urdu').length;
  const bilingualCount = selected.filter(
    (call) => call.language === 'Bilingual'
  ).length;
  const englishCount = selected.filter((call) => call.language === 'English').length;
  const unknownCount = selected.filter((call) => call.language === 'Unknown').length;
  const languageCounts = [urduCount, englishCount, bilingualCount, unknownCount];
  const languagePcts = selected.length
    ? languageCounts.map((count) =>
        Math.round((count / selected.length) * 100)
      )
    : [0, 0, 0, 0];
  if (selected.length > 0) {
    const largestLanguage = languageCounts.indexOf(Math.max(...languageCounts));
    languagePcts[largestLanguage] =
      100 -
      languagePcts.reduce(
        (sum, pct, index) => sum + (index === largestLanguage ? 0 : pct),
        0
      );
  }
  const [urduPct, englishPct, bilingualPct, unknownPct] = languagePcts;
  const metric = (
    id: string,
    label: string,
    value: string
  ): KpiMetric => ({
    id,
    label,
    value,
    delta: '—',
    deltaDirection: 'up',
    deltaTone: 'neutral',
    comparisonLabel: 'Live records · no demo data included',
  });

  return {
    kpis: [
      metric('calls-handled', 'Live calls recorded', String(selected.length)),
      metric('bookings-confirmed', 'Bookings verified', String(confirmedCount)),
      metric('verified-rate', 'Verified booking rate', `${verifiedRate.toFixed(1)}%`),
      metric('recoveries', 'Verified recoveries', String(recoveryCount)),
      metric('unresolved-calls', 'Unresolved calls', String(unresolvedCount)),
    ],
    dailyVolume,
    languageStats: {
      urduPct,
      englishPct,
      bilingualPct,
      unknownPct,
      gaugeRatePct: Number(verifiedRate.toFixed(1)),
      confirmedCount,
      attemptCount: selected.length,
    },
  };
}

export interface AnalyticsSummary {
  avgVerifyMs: number | null;
  medianDurationSec: number | null;
  durationSampleCount: number;
  confirmedCount: number;
  recoveredCount: number;
  failedCount: number;
  pendingCount: number;
  unknownCount: number;
  cancelledCount: number;
  firstPassRatePct: number | null;
  urduCount: number;
  englishCount: number;
  bilingualCount: number;
  unknownLanguageCount: number;
  hourlyLoad: Array<{
    hourLabel: string;
    booked: number;
    open: number;
    unresolved: number;
    failed: number;
  }>;
  languageBreakdown: Array<{
    language: CallLanguage;
    count: number;
    sharePct: number;
    verifiedRatePct: number;
    medianDurationSec: number | null;
  }>;
  intentCategories: Array<{
    label: string;
    count: number;
    confirmed: number;
    sharePct: number;
  }>;
}

function classifyIntentCategory(intent: string): string {
  const lower = intent.toLowerCase();
  if (
    lower === 'intent not captured' ||
    lower === 'unknown' ||
    lower === 'clinic appointment'
  ) {
    return 'Intent not recorded';
  }
  if (lower.includes('cancel')) return 'Cancellations & Changes';
  if (lower.includes('lab') || lower.includes('blood') || lower.includes('mri') || lower.includes('report')) {
    return 'Lab & Diagnostics';
  }
  if (lower.includes('follow-up') || lower.includes('follow up')) {
    return 'Follow-up Consultations';
  }
  if (lower.includes('physiotherapy') || lower.includes('dental') || lower.includes('vaccination')) {
    return 'Therapy, Dental & Vaccines';
  }
  if (lower.includes('specialist') || lower.includes('new visit')) {
    return 'New Specialist Visits';
  }
  return 'Other / unclassified';
}

export function computeAnalyticsSummary(
  calls: CallRecord[],
  slots: ClinicTimeSlot[]
): AnalyticsSummary {
  const verifyLatencies = calls.flatMap((call) => {
    if (call.source === 'live') {
      return call.postCondition.queryId && call.postCondition.latencyMs > 0
        ? [call.postCondition.latencyMs]
        : [];
    }
    return call.steps
      .filter((step) => step.stage === 'Verify' && step.durationMs > 0)
      .map((step) => step.durationMs);
  });

  const avgVerifyMs =
    verifyLatencies.length > 0
      ? Math.round(
          verifyLatencies.reduce((acc, v) => acc + v, 0) / verifyLatencies.length
        )
      : null;

  const durationSamples = calls
    .filter(
      (call): call is CallRecord & { durationSec: number } =>
        call.durationSec !== null &&
        !(call.source === 'live' && call.verifiedStatus === 'pending')
    )
    .map((call) => call.durationSec)
    .sort((left, right) => left - right);
  const medianDurationSec =
    durationSamples.length > 0
      ? Math.round(
          (durationSamples[Math.floor((durationSamples.length - 1) / 2)] +
            durationSamples[Math.floor(durationSamples.length / 2)]) /
            2
        )
      : null;

  const isCancelledCall = (c: CallRecord) =>
    c.intent.toLowerCase().includes('cancel') ||
    (c.slotAssigned?.toLowerCase().includes('cancelled') ?? false);

  const cancelledCount = calls.filter(isCancelledCall).length;
  const confirmedCount = calls.filter(
    (c) => c.verifiedStatus === 'verified' && !isCancelledCall(c)
  ).length;
  const recoveredCount = calls.filter((c) => c.verifiedStatus === 'recovered').length;
  const failedCount = calls.filter((c) => c.verifiedStatus === 'failed').length;
  const pendingCount = calls.filter((c) => c.verifiedStatus === 'pending').length;
  const unknownCount = calls.filter((c) => c.verifiedStatus === 'unknown').length;
  const resolvedCount = calls.length - pendingCount - unknownCount;
  const firstPassRatePct =
    resolvedCount > 0
      ? Number(
          (
            (calls.filter((c) => c.verifiedStatus === 'verified').length /
              resolvedCount) *
            100
          ).toFixed(1)
        )
      : null;

  const urduCount = calls.filter((c) => c.language === 'Urdu').length;
  const englishCount = calls.filter((c) => c.language === 'English').length;
  const bilingualCount = calls.filter((c) => c.language === 'Bilingual').length;
  const unknownLanguageCount = calls.filter((c) => c.language === 'Unknown').length;

  const hours = [8, 9, 10, 11, 12, 13, 14, 15, 16];
  const hourlyLoad = hours.map((h) => {
    const atHour = slots.filter((s) => Math.floor(s.startHour) === h);
    const booked = atHour.filter(
      (s) => s.status === 'verified' || s.status === 'recovered'
    ).length;
    const open = atHour.filter((s) => s.status === 'open').length;
    const unresolved = atHour.filter((s) => s.status === 'unknown').length;
    const failed = atHour.filter((s) => s.status === 'failed').length;
    const suffix = h >= 12 ? 'PM' : 'AM';
    const h12 = h % 12 === 0 ? 12 : h % 12;
    return {
      hourLabel: `${h12} ${suffix}`,
      booked,
      open,
      unresolved,
      failed,
    };
  });

  const languages: CallLanguage[] = ['Urdu', 'Bilingual', 'English', 'Unknown'];
  const languageBreakdown = languages.map((lang) => {
    const matching = calls.filter((c) => c.language === lang);
    const count = matching.length;
    const sharePct =
      calls.length > 0 ? Math.round((count / calls.length) * 100) : 0;
    const passing = matching.filter(
      (c) => c.verifiedStatus === 'verified' || c.verifiedStatus === 'recovered'
    ).length;
    const verifiedRatePct =
      count > 0 ? Math.round((passing / count) * 100) : 0;
    const timedDurations = matching
      .filter(
        (call): call is CallRecord & { durationSec: number } =>
          call.durationSec !== null &&
          !(call.source === 'live' && call.verifiedStatus === 'pending')
      )
      .map((call) => call.durationSec)
      .sort((left, right) => left - right);
    const langMedianDurationSec =
      timedDurations.length > 0
        ? Math.round(
            (timedDurations[Math.floor((timedDurations.length - 1) / 2)] +
              timedDurations[Math.floor(timedDurations.length / 2)]) /
              2
          )
        : null;
    return {
      language: lang,
      count,
      sharePct,
      verifiedRatePct,
      medianDurationSec: langMedianDurationSec,
    };
  });

  const categoryMap = new Map<
    string,
    { label: string; count: number; confirmed: number }
  >();
  for (const call of calls) {
    const label = classifyIntentCategory(call.intent);
    const prev = categoryMap.get(label) ?? { label, count: 0, confirmed: 0 };
    prev.count += 1;
    if (call.verifiedStatus === 'verified' || call.verifiedStatus === 'recovered') {
      prev.confirmed += 1;
    }
    categoryMap.set(label, prev);
  }
  const intentCategories = Array.from(categoryMap.values())
    .map((item) => ({
      ...item,
      sharePct: calls.length > 0 ? Math.round((item.count / calls.length) * 100) : 0,
    }))
    .sort((a, b) => b.count - a.count);

  return {
    avgVerifyMs,
    medianDurationSec,
    durationSampleCount: durationSamples.length,
    confirmedCount,
    recoveredCount,
    failedCount,
    pendingCount,
    unknownCount,
    cancelledCount,
    firstPassRatePct,
    urduCount,
    englishCount,
    bilingualCount,
    unknownLanguageCount,
    hourlyLoad,
    languageBreakdown,
    intentCategories,
  };
}

export interface DoctorDeskMetric {
  doctor: string;
  calls: number;
  confirmed: number;
  recovered: number;
  callback: number;
  unresolved: number;
  cancelled: number;
  verifyRatePct: number | null;
  openSlots: number;
}

export function computeDoctorDeskMetrics(
  calls: CallRecord[],
  slots: ClinicTimeSlot[],
  languageFilter: 'all' | CallLanguage = 'all'
): DoctorDeskMetric[] {
  const filtered =
    languageFilter === 'all'
      ? calls
      : calls.filter((c) => c.language === languageFilter);

  const openByDoctor = new Map<string, number>();
  for (const s of slots) {
    if (s.status === 'open') {
      openByDoctor.set(s.doctor, (openByDoctor.get(s.doctor) ?? 0) + 1);
    }
  }

  const map = new Map<string, DoctorDeskMetric>();
  for (const call of filtered) {
    const key = call.clinicDoctor;
    const entry = map.get(key) ?? {
      doctor: key,
      calls: 0,
      confirmed: 0,
      recovered: 0,
      callback: 0,
      unresolved: 0,
      cancelled: 0,
      verifyRatePct: 0,
      openSlots: openByDoctor.get(key) ?? 0,
    };

    entry.calls += 1;
    const isCancelled =
      call.intent.toLowerCase().includes('cancel') ||
      (call.slotAssigned?.toLowerCase().includes('cancelled') ?? false);
    if (call.verifiedStatus === 'pending' || call.verifiedStatus === 'unknown') {
      entry.unresolved += 1;
    } else if (call.verifiedStatus === 'failed') {
      entry.callback += 1;
    } else if (call.verifiedStatus === 'recovered') {
      entry.recovered += 1;
    } else if (isCancelled) {
      entry.cancelled += 1;
    } else {
      entry.confirmed += 1;
    }
    map.set(key, entry);
  }

  return Array.from(map.values())
    .map((item) => {
      const resolved = item.calls - item.unresolved;
      const passing = resolved - item.callback;
      return {
        ...item,
        verifyRatePct: resolved > 0 ? Math.round((passing / resolved) * 100) : null,
      };
    })
    .sort((a, b) => {
      const callCountOrder = b.calls - a.calls;
      if (callCountOrder !== 0) return callCountOrder;
      if (a.verifyRatePct === null) return b.verifyRatePct === null ? 0 : 1;
      if (b.verifyRatePct === null) return -1;
      return b.verifyRatePct - a.verifyRatePct;
    });
}

export interface OutcomeFunnelItem {
  id:
    | 'confirmed'
    | 'recovered'
    | 'cancelled'
    | 'callback'
    | 'pending'
    | 'unknown';
  label: string;
  description: string;
  count: number;
  sharePct: number;
  sampleCallId?: string;
}

export function computeOutcomeFunnel(calls: CallRecord[]): OutcomeFunnelItem[] {
  const buckets: Record<
    'confirmed' | 'recovered' | 'cancelled' | 'callback' | 'pending' | 'unknown',
    { count: number; sampleCallId?: string }
  > = {
    confirmed: { count: 0 },
    recovered: { count: 0 },
    cancelled: { count: 0 },
    callback: { count: 0 },
    pending: { count: 0 },
    unknown: { count: 0 },
  };

  for (const call of calls) {
    const isCancelled =
      call.intent.toLowerCase().includes('cancel') ||
      (call.slotAssigned?.toLowerCase().includes('cancelled') ?? false);
    const key =
      call.verifiedStatus === 'pending'
        ? 'pending'
        : call.verifiedStatus === 'unknown'
          ? 'unknown'
          : call.verifiedStatus === 'failed'
            ? 'callback'
            : call.verifiedStatus === 'recovered'
              ? 'recovered'
              : isCancelled
                ? 'cancelled'
                : 'confirmed';

    buckets[key].count += 1;
    if (!buckets[key].sampleCallId) {
      buckets[key].sampleCallId = call.id;
    }
  }

  const total = calls.length;
  const pct = (n: number) => (total > 0 ? Math.round((n / total) * 100) : 0);

  return [
    {
      id: 'confirmed',
      label: 'First-pass confirmed',
      description: 'Slot verified in clinic database on initial booking attempt.',
      count: buckets.confirmed.count,
      sharePct: pct(buckets.confirmed.count),
      sampleCallId: buckets.confirmed.sampleCallId,
    },
    {
      id: 'recovered',
      label: 'Conflict auto-recovered',
      description: 'Concurrent lock detected before speech; moved caller to open slot.',
      count: buckets.recovered.count,
      sharePct: pct(buckets.recovered.count),
      sampleCallId: buckets.recovered.sampleCallId,
    },
    {
      id: 'cancelled',
      label: 'Cleanly cancelled',
      description: 'Appointment released and verified open for incoming callers.',
      count: buckets.cancelled.count,
      sharePct: pct(buckets.cancelled.count),
      sampleCallId: buckets.cancelled.sampleCallId,
    },
    {
      id: 'callback',
      label: 'Front-desk callback needed',
      description: 'External gateway or slot overlap routed safely to reception.',
      count: buckets.callback.count,
      sharePct: pct(buckets.callback.count),
      sampleCallId: buckets.callback.sampleCallId,
    },
    {
      id: 'pending',
      label: 'Call in progress',
      description: 'The call is active and does not have a final appointment outcome yet.',
      count: buckets.pending.count,
      sharePct: pct(buckets.pending.count),
      sampleCallId: buckets.pending.sampleCallId,
    },
    {
      id: 'unknown',
      label: 'Outcome unknown',
      description: 'No current applicable verification receipt authorizes a final outcome.',
      count: buckets.unknown.count,
      sharePct: pct(buckets.unknown.count),
      sampleCallId: buckets.unknown.sampleCallId,
    },
  ];
}

export interface LatencyPoint {
  callId: string;
  shortId: string;
  verifyMs: number;
  language: CallLanguage;
  status: CallRecord['verifiedStatus'];
}

export function computeLatencySeries(calls: CallRecord[]): LatencyPoint[] {
  return calls
    .filter((call) => call.source !== 'live' || call.postCondition.queryId !== null)
    .slice(0, 10)
    .reverse()
    .map((c) => {
      const verifyStep = c.steps.find((s) => s.stage === 'Verify');
      return {
        callId: c.id,
        shortId: c.id.replace('CALL-', '#'),
        verifyMs: verifyStep?.durationMs ?? c.postCondition.latencyMs,
        language: c.language,
        status: c.verifiedStatus,
      };
    });
}

