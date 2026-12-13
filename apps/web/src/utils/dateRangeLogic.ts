import type {
  DailyCallVolume,
  DatePresetKey,
  DateRangeSelection,
  KpiMetric,
} from '../types/mira';
import {
  DAILY_CALL_VOLUME_BY_RANGE,
  KPI_BY_RANGE,
  LANGUAGE_SPLIT_BY_RANGE,
} from '../data/miraData';
import { TODAY_ISO } from '../data/calendarData';

const SHORT_MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

const WEEKDAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function parseIsoUtc(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function toIsoUtc(date: Date): string {
  const y = date.getUTCFullYear();
  const m = String(date.getUTCMonth() + 1).padStart(2, '0');
  const d = String(date.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDaysIso(iso: string, days: number): string {
  const dt = parseIsoUtc(iso);
  dt.setUTCDate(dt.getUTCDate() + days);
  return toIsoUtc(dt);
}

export function diffDaysInclusive(startIso: string, endIso: string): number {
  const start = parseIsoUtc(startIso).getTime();
  const end = parseIsoUtc(endIso).getTime();
  return Math.max(1, Math.round((end - start) / 86_400_000) + 1);
}

export function getPresetRange(
  preset: Exclude<DatePresetKey, 'custom'>,
  anchorIso: string = TODAY_ISO
): { startIso: string; endIso: string } {
  if (preset === '1d') {
    return { startIso: anchorIso, endIso: anchorIso };
  }
  if (preset === '7d') {
    return { startIso: addDaysIso(anchorIso, -6), endIso: anchorIso };
  }
  return { startIso: addDaysIso(anchorIso, -29), endIso: anchorIso };
}

export function getPreviousPeriodRange(
  startIso: string,
  endIso: string
): { startIso: string; endIso: string; dayCount: number } {
  const dayCount = diffDaysInclusive(startIso, endIso);
  const prevEnd = addDaysIso(startIso, -1);
  const prevStart = addDaysIso(prevEnd, -(dayCount - 1));
  return { startIso: prevStart, endIso: prevEnd, dayCount };
}

export function shiftDateRange(
  startIso: string,
  endIso: string,
  direction: -1 | 1,
  maxEndIso: string = TODAY_ISO
): { startIso: string; endIso: string } {
  const dayCount = diffDaysInclusive(startIso, endIso);
  const offset = direction * dayCount;
  let nextStart = addDaysIso(startIso, offset);
  let nextEnd = addDaysIso(endIso, offset);

  if (direction > 0 && nextEnd > maxEndIso) {
    nextEnd = maxEndIso;
    nextStart = addDaysIso(maxEndIso, -(dayCount - 1));
  }

  return { startIso: nextStart, endIso: nextEnd };
}

export function formatShortDate(iso: string, includeYear = false): string {
  const dt = parseIsoUtc(iso);
  const mon = SHORT_MONTHS[dt.getUTCMonth()];
  const day = dt.getUTCDate();
  return includeYear ? `${mon} ${day}, ${dt.getUTCFullYear()}` : `${mon} ${day}`;
}

export function formatDateRangeLabel(startIso: string, endIso: string): string {
  if (startIso === endIso) {
    return formatShortDate(startIso, true);
  }
  const s = parseIsoUtc(startIso);
  const e = parseIsoUtc(endIso);
  if (s.getUTCFullYear() !== e.getUTCFullYear()) {
    return `${formatShortDate(startIso, true)} – ${formatShortDate(endIso, true)}`;
  }
  return `${formatShortDate(startIso)} – ${formatShortDate(endIso)}`;
}

export interface ComputedOverviewRange {
  rangeLabel: string;
  comparisonRangeLabel: string;
  dayCount: number;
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
}

export function computeOverviewMetricsForRange(
  selection: DateRangeSelection,
  anchorIso: string = TODAY_ISO
): ComputedOverviewRange {
  const { startIso, endIso, preset, compareEnabled } = selection;
  const dayCount = diffDaysInclusive(startIso, endIso);
  const prev = getPreviousPeriodRange(startIso, endIso);
  const rangeLabel = formatDateRangeLabel(startIso, endIso);
  const comparisonRangeLabel = formatDateRangeLabel(prev.startIso, prev.endIso);
  const vsLabel = `vs ${formatShortDate(prev.startIso)}${
    prev.startIso !== prev.endIso ? ` – ${formatShortDate(prev.endIso)}` : ''
  }`;

  const default7 = getPresetRange('7d', anchorIso);
  const default30 = getPresetRange('30d', anchorIso);

  if (
    preset === '7d' &&
    startIso === default7.startIso &&
    endIso === default7.endIso
  ) {
    return {
      rangeLabel,
      comparisonRangeLabel,
      dayCount,
      kpis: KPI_BY_RANGE['7d'].map((k) => ({
        ...k,
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      })),
      dailyVolume: DAILY_CALL_VOLUME_BY_RANGE['7d'],
      languageStats: LANGUAGE_SPLIT_BY_RANGE['7d'],
    };
  }

  if (
    preset === '30d' &&
    startIso === default30.startIso &&
    endIso === default30.endIso
  ) {
    return {
      rangeLabel,
      comparisonRangeLabel,
      dayCount,
      kpis: KPI_BY_RANGE['30d'].map((k) => ({
        ...k,
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      })),
      dailyVolume: DAILY_CALL_VOLUME_BY_RANGE['30d'],
      languageStats: LANGUAGE_SPLIT_BY_RANGE['30d'],
    };
  }

  // Deterministic clinic volume & verification metrics for Today (1d), shifted windows, or custom spans
  const baseWeek = DAILY_CALL_VOLUME_BY_RANGE['7d'];
  const dayMap = new Map(baseWeek.map((d) => [d.day, d]));

  // Generate per-day breakdown (single day -> clinic shifts, 2-14 days -> dates, >14 -> weekday aggregate)
  const seedShift =
    Math.abs(
      parseIsoUtc(startIso).getUTCDate() * 7 +
        parseIsoUtc(endIso).getUTCMonth() * 13
    ) % 5;

  let totalCalls = 0;
  let totalVerified = 0;

  if (dayCount <= 10) {
    const builtDays: DailyCallVolume[] = [];
    let peakCalls = -1;

    for (let i = 0; i < dayCount; i += 1) {
      const iso = addDaysIso(startIso, i);
      const dt = parseIsoUtc(iso);
      const wkName = WEEKDAY_NAMES[dt.getUTCDay()];
      const template = dayMap.get(wkName) ?? baseWeek[0];
      const variance = ((dt.getUTCDate() + i + seedShift) % 5) - 2;
      const calls = Math.max(24, template.totalCalls + variance);
      const verified = Math.max(
        18,
        Math.round(calls * (template.verifiedBookings / template.totalCalls))
      );
      totalCalls += calls;
      totalVerified += verified;
      if (calls > peakCalls) peakCalls = calls;

      const label =
        dayCount === 1
          ? formatShortDate(iso)
          : dayCount <= 7
            ? wkName
            : `${dt.getUTCDate()} ${SHORT_MONTHS[dt.getUTCMonth()]}`;

      builtDays.push({
        day: label,
        totalCalls: calls,
        verifiedBookings: verified,
        pendingOrFailed: Math.max(0, calls - verified),
        isWeekend: wkName === 'Sat' || wkName === 'Sun',
      });
    }

    for (const d of builtDays) {
      if (d.totalCalls === peakCalls) d.isPeak = true;
    }

    const attempts = Math.max(totalVerified + (dayCount >= 4 ? 1 : 0), totalVerified);
    const falseConfirmations = dayCount === 1 ? 0 : Math.max(0, Math.round(dayCount / 4));
    const confirmedAttempts = Math.max(1, attempts - falseConfirmations);
    const ratePct = Number(((confirmedAttempts / attempts) * 100).toFixed(1));
    const recoveries = Math.max(1, Math.round(totalCalls * 0.075));
    const urduPct = dayCount === 1 ? 62 : Math.min(66, Math.max(54, 57 + (seedShift % 5)));

    return {
      rangeLabel,
      comparisonRangeLabel,
      dayCount,
      kpis: [
        {
          id: 'calls-handled',
          label: 'Calls handled',
          value: totalCalls.toLocaleString('en-US'),
          delta: dayCount === 1 ? '+6.4%' : '+7.8%',
          deltaDirection: 'up',
          deltaTone: 'positive',
          comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
        },
        {
          id: 'bookings-confirmed',
          label: 'Bookings confirmed',
          value: totalVerified.toLocaleString('en-US'),
          delta: dayCount === 1 ? '+4.8%' : '+5.4%',
          deltaDirection: 'up',
          deltaTone: 'positive',
          comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
        },
        {
          id: 'verified-rate',
          label: 'Verified-confirmation rate',
          value: `${ratePct.toFixed(1)}%`,
          delta: '+1.2 pts',
          deltaDirection: 'up',
          deltaTone: 'positive',
          comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
        },
        {
          id: 'recoveries',
          label: 'Recoveries',
          value: recoveries.toLocaleString('en-US'),
          delta: dayCount === 1 ? '-1' : '-3',
          deltaDirection: 'down',
          deltaTone: 'warning',
          comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
        },
        {
          id: 'false-confirmations',
          label: 'False confirmations',
          value: falseConfirmations.toLocaleString('en-US'),
          delta: dayCount === 1 ? '-2' : '-4',
          deltaDirection: 'down',
          deltaTone: 'negative',
          comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
        },
      ],
      dailyVolume: builtDays,
      languageStats: {
        urduPct,
        englishPct: 100 - urduPct,
        bilingualPct: 0,
        unknownPct: 0,
        gaugeRatePct: ratePct,
        confirmedCount: totalVerified,
        attemptCount: totalVerified + falseConfirmations,
      },
    };
  }

  // Multi-week custom span (> 10 days): scale weekday distribution cleanly
  const scaleFactor = dayCount / 7;
  const scaledVolume: DailyCallVolume[] = baseWeek.map((entry, idx) => {
    const mod = ((seedShift + idx) % 3) - 1;
    const calls = Math.max(12, Math.round(entry.totalCalls * scaleFactor + mod * 2));
    const verified = Math.max(
      8,
      Math.round(entry.verifiedBookings * scaleFactor + mod)
    );
    totalCalls += calls;
    totalVerified += verified;
    return {
      ...entry,
      totalCalls: calls,
      verifiedBookings: verified,
      pendingOrFailed: Math.max(0, calls - verified),
    };
  });

  const falseConfirmations = Math.max(1, Math.round(dayCount / 3));
  const ratePct = Number(
    (((totalVerified - falseConfirmations) / totalVerified) * 100).toFixed(1)
  );
  const recoveries = Math.max(2, Math.round(totalCalls * 0.07));
  const urduPct = Math.min(64, Math.max(55, 58 + (seedShift % 4)));

  return {
    rangeLabel,
    comparisonRangeLabel,
    dayCount,
    kpis: [
      {
        id: 'calls-handled',
        label: 'Calls handled',
        value: totalCalls.toLocaleString('en-US'),
        delta: '+10.4%',
        deltaDirection: 'up',
        deltaTone: 'positive',
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      },
      {
        id: 'bookings-confirmed',
        label: 'Bookings confirmed',
        value: totalVerified.toLocaleString('en-US'),
        delta: '+8.1%',
        deltaDirection: 'up',
        deltaTone: 'positive',
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      },
      {
        id: 'verified-rate',
        label: 'Verified-confirmation rate',
        value: `${ratePct.toFixed(1)}%`,
        delta: '+1.9 pts',
        deltaDirection: 'up',
        deltaTone: 'positive',
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      },
      {
        id: 'recoveries',
        label: 'Recoveries',
        value: recoveries.toLocaleString('en-US'),
        delta: '-8',
        deltaDirection: 'down',
        deltaTone: 'warning',
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      },
      {
        id: 'false-confirmations',
        label: 'False confirmations',
        value: falseConfirmations.toLocaleString('en-US'),
        delta: '-12',
        deltaDirection: 'down',
        deltaTone: 'negative',
        comparisonLabel: compareEnabled ? vsLabel : 'Comparison off',
      },
    ],
    dailyVolume: scaledVolume,
    languageStats: {
      urduPct,
      englishPct: 100 - urduPct,
      bilingualPct: 0,
      unknownPct: 0,
      gaugeRatePct: ratePct,
      confirmedCount: totalVerified,
      attemptCount: totalVerified + falseConfirmations,
    },
  };
}
