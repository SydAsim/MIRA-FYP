import { useId, useMemo, useState } from 'react';
import {
  Activity,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Clock,
  Download,
  Globe,
  RotateCcw,
  ShieldCheck,
  Stethoscope,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {
  CallLanguage,
  CallRecord,
  ClinicTimeSlot,
  DailyCallVolume,
  DatePresetKey,
  KpiMetric,
  VerificationOutcome,
} from '../types/mira';
import { formatDuration } from '../utils/miraLogic';
import {
  computeAnalyticsSummary,
  computeDoctorDeskMetrics,
  computeLatencySeries,
  computeOutcomeFunnel,
  getKpiVisualMeta,
  type LatencyPoint,
} from '../utils/analyticsLogic';

interface AnalyticsScreenProps {
  calls: CallRecord[];
  slots: ClinicTimeSlot[];
  kpis: KpiMetric[];
  dailyVolume: DailyCallVolume[];
  languageStats: {
    gaugeRatePct: number;
    confirmedCount: number;
    attemptCount: number;
  };
  rangeLabel: string;
  datePreset?: DatePresetKey;
  compareEnabled?: boolean;
  onInspectCall?: (callId: string) => void;
  onOpenAllCalls?: (filters?: {
    status?: 'all' | VerificationOutcome;
    language?: 'all' | CallLanguage;
  }) => void;
  onExportCsv?: () => void;
}

type ChartMode = 'volume' | 'hourly' | 'latency';

interface VolumeTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: DailyCallVolume }>;
}

function VolumeTooltip({ active, payload }: VolumeTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0].payload;
  const convPct = item.totalCalls > 0 ? Math.round((item.verifiedBookings / item.totalCalls) * 100) : 0;
  return (
    <div className="rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-surface)] px-3 py-2.5 shadow-md text-[12px]">
      <div className="font-semibold text-[var(--mira-text)] mb-1.5">{item.day}</div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-text-muted)] tabular-nums">
        <span>Total calls</span>
        <span className="font-semibold text-[var(--mira-text)]">{item.totalCalls}</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-accent)] tabular-nums">
        <span>Confirmed bookings</span>
        <span className="font-semibold">{item.verifiedBookings} ({convPct}%)</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-text-muted)] tabular-nums">
        <span>Unbooked / callback</span>
        <span className="font-semibold text-[var(--mira-text)]">{item.pendingOrFailed}</span>
      </div>
    </div>
  );
}

interface HourlyTooltipProps {
  active?: boolean;
  payload?: Array<{
    payload: {
      hourLabel: string;
      booked: number;
      open: number;
      unresolved: number;
      failed: number;
    };
  }>;
}

function HourlyTooltip({ active, payload }: HourlyTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0].payload;
  return (
    <div className="rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-surface)] px-3 py-2.5 shadow-md text-[12px]">
      <div className="font-semibold text-[var(--mira-text)] mb-1.5">{item.hourLabel}</div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-accent)] tabular-nums">
        <span>Booked slots</span>
        <span className="font-semibold">{item.booked}</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-text-muted)] tabular-nums">
        <span>Open slots</span>
        <span className="font-semibold text-[var(--mira-text)]">{item.open}</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-slate-500 tabular-nums">
        <span>Unresolved slots</span>
        <span className="font-semibold">{item.unresolved}</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-danger)] tabular-nums">
        <span>Failed slots</span>
        <span className="font-semibold">{item.failed}</span>
      </div>
    </div>
  );
}

interface LatencyTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: LatencyPoint }>;
}

function LatencyTooltip({ active, payload }: LatencyTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0].payload;
  return (
    <div className="rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-surface)] px-3 py-2.5 shadow-md text-[12px]">
      <div className="font-semibold text-[var(--mira-text)] mb-1">{item.callId}</div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-text-muted)] tabular-nums">
        <span>DB post-check</span>
        <span className="font-semibold text-[var(--mira-text)]">{item.verifyMs} ms</span>
      </div>
      <div className="flex items-center justify-between gap-5 text-[var(--mira-text-muted)]">
        <span>Language</span>
        <span className="font-medium text-[var(--mira-text)]">{item.language}</span>
      </div>
    </div>
  );
}

export function AnalyticsScreen({
  calls,
  slots,
  kpis,
  dailyVolume,
  languageStats,
  rangeLabel,
  datePreset = '7d',
  compareEnabled = true,
  onInspectCall,
  onOpenAllCalls,
  onExportCsv,
}: AnalyticsScreenProps) {
  const [chartMode, setChartMode] = useState<ChartMode>('volume');
  const [deskLangFilter, setDeskLangFilter] = useState<'all' | CallLanguage>('all');
  const uid = useId().replace(/:/g, '');

  const fullSummary = useMemo(
    () => computeAnalyticsSummary(calls, slots),
    [calls, slots]
  );

  const doctorDeskMetrics = useMemo(
    () => computeDoctorDeskMetrics(calls, slots, deskLangFilter),
    [calls, slots, deskLangFilter]
  );

  const outcomeFunnel = useMemo(() => computeOutcomeFunnel(calls), [calls]);
  const latencySeries = useMemo(() => computeLatencySeries(calls), [calls]);

  const totalSlots = slots.length;
  const bookedVerifiedSlots = slots.filter((s) => s.status === 'verified').length;
  const bookedRecoveredSlots = slots.filter((s) => s.status === 'recovered').length;
  const bookedOtherSlots = slots.filter((s) => s.status === 'failed').length;
  const unknownSlots = slots.filter((s) => s.status === 'unknown').length;
  const bookedSlots = bookedVerifiedSlots + bookedRecoveredSlots;
  const openSlotsCount = slots.filter((s) => s.status === 'open').length;
  const utilizationPct =
    totalSlots > 0 ? Math.round((bookedSlots / totalSlots) * 100) : null;

  const callsHandledKpi = kpis.find((k) => k.id === 'calls-handled');
  const verifiedRateKpi = kpis.find((k) => k.id === 'verified-rate');
  const recoveriesKpi = kpis.find((k) => k.id === 'recoveries');

  const verifiedMeta = getKpiVisualMeta('verified-rate', datePreset);
  const callsMeta = getKpiVisualMeta('calls-handled', datePreset);
  const recoveriesMeta = getKpiVisualMeta('recoveries', datePreset);

  const verifiedSpark = verifiedMeta.trendPoints.map((v, i) => ({ i, v }));
  const callsSpark = callsMeta.trendPoints.map((v, i) => ({ i, v }));
  const recoveriesSpark = recoveriesMeta.trendPoints.map((v, i) => ({ i, v }));
  const showSampleTrends = !kpis.some((kpi) => kpi.deltaTone === 'neutral');

  // Donut segments for Language & Visit mix
  const ringRadius = 42;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const urduArc = (fullSummary.urduCount / Math.max(1, calls.length)) * ringCircumference;
  const bilingualArc = (fullSummary.bilingualCount / Math.max(1, calls.length)) * ringCircumference;
  const englishArc = (fullSummary.englishCount / Math.max(1, calls.length)) * ringCircumference;
  const unknownLanguageArc =
    (fullSummary.unknownLanguageCount / Math.max(1, calls.length)) *
    ringCircumference;

  const surfaceClass =
    'bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5';

  const kpiCardClass =
    'bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] hover:border-[var(--mira-border-strong)] shadow-[var(--mira-shadow-card)] hover:shadow-[var(--mira-shadow-card-hover)] p-4 flex flex-col justify-between transition-all duration-200';

  return (
    <div className="space-y-4">
      {/* Row 1: 4 Visual Operational Analytics KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {/* Card 1: Booking verification rate */}
        <section className={kpiCardClass} aria-label="Booking verification rate">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium text-[var(--mira-text-muted)]">
              Booking verification rate
            </span>
            <span
              className="w-7 h-7 rounded-[9px] bg-[var(--mira-accent-tint)] border border-[var(--mira-accent-soft-border)] text-[var(--mira-accent)] flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <ShieldCheck className="w-3.5 h-3.5" strokeWidth={1.85} />
            </span>
          </div>

          <div className="mt-2.5 flex items-end justify-between gap-2">
            <div>
              <div className="text-[30px] font-semibold tracking-[-0.03em] text-[var(--mira-text)] tabular-nums leading-none">
                {languageStats.gaugeRatePct.toFixed(1)}%
              </div>
              {compareEnabled && verifiedRateKpi && (
                <div className="mt-1.5 inline-flex items-center gap-0.5 text-[11.5px] font-semibold text-[var(--mira-accent)] tabular-nums">
                  <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
                  <span>{verifiedRateKpi.delta}</span>
                </div>
              )}
            </div>

            {showSampleTrends && (
            <div className="w-[84px] h-[44px] shrink-0" aria-hidden="true">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={verifiedSpark} margin={{ top: 4, right: 2, left: 2, bottom: 2 }}>
                  <defs>
                    <linearGradient id={`${uid}-vr`} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--mira-accent)" stopOpacity={0.28} />
                      <stop offset="100%" stopColor="var(--mira-accent)" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <YAxis hide domain={['dataMin - 0.5', 'dataMax + 0.3']} />
                  <Area
                    type="monotone"
                    dataKey="v"
                    stroke="var(--mira-accent)"
                    strokeWidth={2}
                    fill={`url(#${uid}-vr)`}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            )}
          </div>

          <div className="mt-2.5 text-[12px] text-[var(--mira-text-muted)] tabular-nums">
            {languageStats.confirmedCount.toLocaleString('en-US')} of{' '}
            {languageStats.attemptCount.toLocaleString('en-US')} calls have verified outcomes ·{' '}
            <span className="whitespace-nowrap">{rangeLabel}</span>
          </div>
        </section>

        {/* Card 2: Median call duration and verification check */}
        <section className={kpiCardClass} aria-label="Median call duration and verification check">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium text-[var(--mira-text-muted)]">
              Median call duration
            </span>
            <span
              className="w-7 h-7 rounded-[9px] bg-sky-500/12 border border-sky-500/25 text-sky-600 dark:text-sky-300 flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <Clock className="w-3.5 h-3.5" strokeWidth={1.85} />
            </span>
          </div>

          <div className="mt-2.5 flex items-end justify-between gap-2">
            <div>
              <div className="flex items-baseline gap-2">
                <span className="text-[30px] font-semibold tracking-[-0.03em] text-[var(--mira-text)] tabular-nums leading-none">
                  {fullSummary.medianDurationSec === null
                    ? '—'
                    : formatDuration(fullSummary.medianDurationSec)}
                </span>
              </div>
              <div className="mt-1.5 text-[11.5px] font-semibold text-sky-600 dark:text-sky-300 tabular-nums">
                {fullSummary.avgVerifyMs === null
                  ? 'No receipt check'
                  : `${fullSummary.avgVerifyMs} ms DB check`}
              </div>
            </div>

            {showSampleTrends && (
            <div className="w-[84px] h-[44px] shrink-0" aria-hidden="true">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={callsSpark} margin={{ top: 4, right: 2, left: 2, bottom: 2 }}>
                  <defs>
                    <linearGradient id={`${uid}-cs`} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#0284c7" stopOpacity={0.26} />
                      <stop offset="100%" stopColor="#0284c7" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <YAxis hide domain={['dataMin - 2', 'dataMax + 2']} />
                  <Area
                    type="monotone"
                    dataKey="v"
                    stroke="#0284c7"
                    strokeWidth={2}
                    fill={`url(#${uid}-cs)`}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            )}
          </div>

          <div className="mt-2.5 text-[12px] text-[var(--mira-text-muted)] tabular-nums">
            {fullSummary.durationSampleCount} of {callsHandledKpi?.value ?? calls.length} calls with measurable duration ·{' '}
            {fullSummary.firstPassRatePct === null
              ? '—'
              : `${fullSummary.firstPassRatePct}%`}{' '}
            first-pass
          </div>
        </section>

        {/* Card 3: Clinic slot utilization */}
        <section className={kpiCardClass} aria-label="Verified clinic schedule utilization">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium text-[var(--mira-text-muted)]">
              Verified slot utilization
            </span>
            <span
              className="w-7 h-7 rounded-[9px] bg-[var(--mira-accent-tint)] border border-[var(--mira-accent-soft-border)] text-[var(--mira-accent)] flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <Activity className="w-3.5 h-3.5" strokeWidth={1.85} />
            </span>
          </div>

          <div className="mt-2.5 flex items-baseline justify-between gap-2">
            <div className="text-[30px] font-semibold tracking-[-0.03em] text-[var(--mira-text)] tabular-nums leading-none">
              {utilizationPct === null ? '—' : `${utilizationPct}%`}
            </div>
            <div className="text-[11.5px] font-medium text-[var(--mira-text-muted)] tabular-nums">
              {totalSlots === 0 ? 'No scheduled slots' : `${openSlotsCount} open slots`}
            </div>
          </div>

          <div className="mt-3">
            {/* Multi-segment capacity bar */}
            <div className="h-2 w-full rounded-full bg-[var(--mira-surface-muted)] overflow-hidden flex gap-0.5">
              {bookedVerifiedSlots > 0 && (
                <div
                  className="h-full bg-[var(--mira-accent)] transition-all duration-300"
                  style={{ width: `${(bookedVerifiedSlots / Math.max(1, totalSlots)) * 100}%` }}
                  title={`${bookedVerifiedSlots} confirmed`}
                />
              )}
              {bookedRecoveredSlots > 0 && (
                <div
                  className="h-full bg-[var(--mira-warning-fill)] transition-all duration-300"
                  style={{ width: `${(bookedRecoveredSlots / Math.max(1, totalSlots)) * 100}%` }}
                  title={`${bookedRecoveredSlots} recovered`}
                />
              )}
              {bookedOtherSlots > 0 && (
                <div
                  className="h-full bg-[var(--mira-danger-fill)] transition-all duration-300"
                  style={{ width: `${(bookedOtherSlots / Math.max(1, totalSlots)) * 100}%` }}
                  title={`${bookedOtherSlots} failed`}
                />
              )}
              {unknownSlots > 0 && (
                <div
                  className="h-full bg-slate-400 transition-all duration-300"
                  style={{ width: `${(unknownSlots / Math.max(1, totalSlots)) * 100}%` }}
                  title={`${unknownSlots} outcome unknown`}
                />
              )}
            </div>
            <div className="mt-2 text-[12px] text-[var(--mira-text-muted)] tabular-nums">
              {bookedSlots} verified · {unknownSlots} unresolved · {bookedOtherSlots} failed · {openSlotsCount} open
            </div>
          </div>
        </section>

        {/* Card 4: Conflict recoveries */}
        <section className={kpiCardClass} aria-label="Conflict auto-recoveries and escalations">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium text-[var(--mira-text-muted)]">
              Conflict recoveries
            </span>
            <span
              className="w-7 h-7 rounded-[9px] bg-[var(--mira-warning-tint)] border border-[var(--mira-warning-border)] text-[var(--mira-warning)] flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.85} />
            </span>
          </div>

          <div className="mt-2.5 flex items-end justify-between gap-2">
            <div>
              <div className="text-[30px] font-semibold tracking-[-0.03em] text-[var(--mira-text)] tabular-nums leading-none">
                {recoveriesKpi?.value ?? fullSummary.recoveredCount}
              </div>
              {compareEnabled && recoveriesKpi && (
                <div className="mt-1.5 inline-flex items-center gap-0.5 text-[11.5px] font-semibold text-[var(--mira-warning)] tabular-nums">
                  <ArrowDownRight className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
                  <span>{recoveriesKpi.delta} vs prior</span>
                </div>
              )}
            </div>

            {showSampleTrends && (
            <div className="w-[84px] h-[44px] shrink-0" aria-hidden="true">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={recoveriesSpark} margin={{ top: 4, right: 0, left: 0, bottom: 2 }}>
                  <Bar
                    dataKey="v"
                    fill="var(--mira-warning-fill)"
                    radius={[3, 3, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
            )}
          </div>

          <div className="mt-2.5 text-[12px] text-[var(--mira-text-muted)] tabular-nums whitespace-nowrap overflow-hidden text-ellipsis">
            {fullSummary.failedCount} verification failures ·{' '}
            {fullSummary.pendingCount + fullSummary.unknownCount} unresolved
          </div>
        </section>
      </div>

      {/* Row 2: Multi-Mode Demand & Latency Chart (7 cols) + Language Ring & Intent Mix (5 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <section className={`${surfaceClass} xl:col-span-7 flex flex-col justify-between`}>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="text-[15.5px] font-semibold text-[var(--mira-text)]">
                {chartMode === 'volume'
                  ? 'Call demand & verified bookings'
                  : chartMode === 'hourly'
                    ? 'Hourly clinic slot load'
                    : 'Database post-condition check latency'}
              </h2>
              <p className="text-[12.5px] text-[var(--mira-text-muted)] mt-0.5">
                {chartMode === 'volume'
                  ? `Daily reception volume vs verified appointments (${rangeLabel})`
                  : chartMode === 'hourly'
                    ? 'Booked vs open appointment slots across 8 AM – 4 PM'
                    : 'Verification query duration before MIRA speaks confirmation (click bar to inspect)'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <div
                className="inline-flex items-center p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
                role="tablist"
                aria-label="Analytics chart view"
              >
                {[
                  { id: 'volume' as ChartMode, label: 'Call Trend' },
                  { id: 'hourly' as ChartMode, label: 'Hourly Slots' },
                  { id: 'latency' as ChartMode, label: 'Verify Speed' },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={chartMode === tab.id}
                    onClick={() => setChartMode(tab.id)}
                    className={`px-2.5 py-1 text-[12px] font-semibold rounded-[8px] transition-colors whitespace-nowrap shrink-0 ${
                      chartMode === tab.id
                        ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] shadow-xs'
                        : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              {onExportCsv && (
                <button
                  type="button"
                  onClick={onExportCsv}
                  className="inline-flex items-center gap-1.5 h-8 px-3 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-muted)] text-[12px] font-medium text-[var(--mira-text)] transition-colors whitespace-nowrap shrink-0"
                  aria-label="Export analytics report CSV"
                >
                  <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Export CSV</span>
                </button>
              )}
            </div>
          </div>

          <div className="h-[260px] w-full" data-testid="analytics-primary-chart">
            <ResponsiveContainer width="100%" height="100%">
              {chartMode === 'volume' ? (
                <ComposedChart
                  data={dailyVolume}
                  margin={{ top: 10, right: 8, left: -16, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id={`${uid}-volArea`} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--mira-accent)" stopOpacity={0.2} />
                      <stop offset="100%" stopColor="var(--mira-accent)" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="rgba(148,163,184,0.22)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="day"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: '#718096', fontSize: 11.5 }}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                    tick={{ fill: '#718096', fontSize: 11.5 }}
                  />
                  <Tooltip content={<VolumeTooltip />} />
                  <Area
                    type="monotone"
                    dataKey="totalCalls"
                    name="Total calls"
                    stroke="rgba(var(--mira-accent-rgb), 0.5)"
                    strokeWidth={2}
                    fill={`url(#${uid}-volArea)`}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="verifiedBookings"
                    name="Verified bookings"
                    fill="var(--mira-accent)"
                    barSize={26}
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              ) : chartMode === 'hourly' ? (
                <BarChart
                  data={fullSummary.hourlyLoad}
                  margin={{ top: 10, right: 8, left: -16, bottom: 0 }}
                  barCategoryGap="22%"
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="rgba(148,163,184,0.22)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="hourLabel"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: '#718096', fontSize: 11.5 }}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                    tick={{ fill: '#718096', fontSize: 11.5 }}
                  />
                  <Tooltip content={<HourlyTooltip />} />
                  <Bar
                    dataKey="booked"
                    stackId="slotCap"
                    name="Verified / recovered"
                    fill="var(--mira-accent)"
                    radius={[0, 0, 4, 4]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="unresolved"
                    stackId="slotCap"
                    name="Unresolved slots"
                    fill="#94a3b8"
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="failed"
                    stackId="slotCap"
                    name="Failed slots"
                    fill="var(--mira-danger-fill)"
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="open"
                    stackId="slotCap"
                    name="Open slots"
                    fill="rgba(var(--mira-accent-rgb), 0.22)"
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              ) : (
                <BarChart
                  data={latencySeries}
                  margin={{ top: 14, right: 8, left: -10, bottom: 0 }}
                  barCategoryGap="26%"
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="rgba(148,163,184,0.22)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="shortId"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: '#718096', fontSize: 11.5 }}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    unit="ms"
                    tick={{ fill: '#718096', fontSize: 11 }}
                  />
                  <Tooltip content={<LatencyTooltip />} />
                  <ReferenceLine
                    y={200}
                    stroke="var(--mira-warning-fill)"
                    strokeDasharray="4 4"
                    label={{
                      value: '200 ms target',
                      position: 'insideTopLeft',
                      dy: -16,
                      fill: '#8e5b12',
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  />
                  <Bar
                    dataKey="verifyMs"
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={false}
                    className="cursor-pointer"
                    onClick={(data) => {
                      const pt = data as unknown as LatencyPoint;
                      if (pt?.callId) onInspectCall?.(pt.callId);
                    }}
                  >
                    {latencySeries.map((entry) => (
                      <Cell
                        key={entry.callId}
                        fill={
                          entry.status === 'failed'
                            ? 'var(--mira-danger-fill)'
                            : entry.status === 'recovered'
                              ? 'var(--mira-warning-fill)'
                              : entry.status === 'pending' || entry.status === 'unknown'
                                ? '#94a3b8'
                              : 'var(--mira-accent)'
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>

          <div className="mt-3 pt-3 border-t border-[var(--mira-border)] flex flex-wrap items-center justify-between gap-3 text-[12px] text-[var(--mira-text-muted)]">
            {chartMode === 'latency' ? (
              <div className="flex flex-wrap items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-accent)]" aria-hidden="true" />
                  <span>First-pass verified</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-warning-fill)]" aria-hidden="true" />
                  <span>Recovered conflict</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-danger-fill)]" aria-hidden="true" />
                  <span>Timeout / escalated</span>
                </span>
              </div>
            ) : (
              <div className="flex items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-accent)]" aria-hidden="true" />
                  <span>{chartMode === 'volume' ? 'Confirmed bookings' : 'Verified / recovered'}</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="w-2.5 h-2.5 rounded-[3px]"
                    style={{ backgroundColor: 'rgba(var(--mira-accent-rgb), 0.35)' }}
                    aria-hidden="true"
                  />
                  <span>{chartMode === 'volume' ? 'Total incoming calls' : 'Open slots'}</span>
                </span>
                {chartMode === 'hourly' && (
                  <>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-[3px] bg-slate-400" aria-hidden="true" />
                      <span>Unresolved</span>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-danger-fill)]" aria-hidden="true" />
                      <span>Failed</span>
                    </span>
                  </>
                )}
              </div>
            )}
            <span className="tabular-nums">
              {chartMode === 'volume'
                ? `${rangeLabel} · ${dailyVolume.length} days`
                : chartMode === 'hourly'
                  ? `${totalSlots} scheduled clinic slots`
                  : fullSummary.avgVerifyMs === null
                    ? 'No receipt-check timings are available'
                    : `Avg ${fullSummary.avgVerifyMs} ms across ${latencySeries.length} calls`}
            </span>
          </div>
        </section>

        {/* Right Panel: Language Ring + Top Caller Intents */}
        <section className={`${surfaceClass} xl:col-span-5 flex flex-col justify-between gap-4`}>
          <div>
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Globe className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.8} aria-hidden="true" />
                <h2 className="text-[15.5px] font-semibold text-[var(--mira-text)]">
                  Language &amp; visit mix
                </h2>
              </div>
              <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                {fullSummary.languageBreakdown
                  .filter((item) => item.count > 0)
                  .map((item) => `${item.sharePct}% ${item.language}`)
                  .join(' · ')}
              </span>
            </div>

            <div className="flex items-center gap-4">
              {/* Crisp 3-segment SVG Donut */}
              <div className="relative w-[106px] h-[106px] shrink-0">
                <svg viewBox="0 0 106 106" className="w-full h-full -rotate-90" aria-hidden="true">
                  <circle
                    cx="53"
                    cy="53"
                    r={ringRadius}
                    fill="none"
                    stroke="var(--mira-surface-muted)"
                    strokeWidth="12"
                  />
                  {/* Urdu */}
                  <circle
                    cx="53"
                    cy="53"
                    r={ringRadius}
                    fill="none"
                    stroke="var(--mira-accent)"
                    strokeWidth="12"
                    strokeDasharray={`${urduArc} ${ringCircumference}`}
                    strokeDashoffset={0}
                  />
                  {/* Bilingual */}
                  <circle
                    cx="53"
                    cy="53"
                    r={ringRadius}
                    fill="none"
                    stroke="var(--mira-warning-fill)"
                    strokeWidth="12"
                    strokeDasharray={`${bilingualArc} ${ringCircumference}`}
                    strokeDashoffset={-urduArc}
                  />
                  {/* English */}
                  <circle
                    cx="53"
                    cy="53"
                    r={ringRadius}
                    fill="none"
                    stroke="#0284c7"
                    strokeWidth="12"
                    strokeDasharray={`${englishArc} ${ringCircumference}`}
                    strokeDashoffset={-(urduArc + bilingualArc)}
                  />
                  {/* Unknown */}
                  <circle
                    cx="53"
                    cy="53"
                    r={ringRadius}
                    fill="none"
                    stroke="#94a3b8"
                    strokeWidth="12"
                    strokeDasharray={`${unknownLanguageArc} ${ringCircumference}`}
                    strokeDashoffset={-(urduArc + bilingualArc + englishArc)}
                  />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                  <span className="text-[18px] font-bold text-[var(--mira-text)] tabular-nums leading-none">
                    {calls.length}
                  </span>
                  <span className="text-[10.5px] text-[var(--mira-text-muted)] mt-0.5">calls</span>
                </div>
              </div>

              {/* Clickable Language Rows */}
              <div className="flex-1 min-w-0 divide-y divide-[var(--mira-border)]">
                {fullSummary.languageBreakdown.map((item) => {
                  const dotColor =
                    item.language === 'Urdu'
                      ? 'bg-[var(--mira-accent)]'
                      : item.language === 'Bilingual'
                        ? 'bg-[var(--mira-warning-fill)]'
                        : item.language === 'English'
                          ? 'bg-sky-600'
                          : 'bg-slate-400';
                  return (
                    <button
                      key={item.language}
                      type="button"
                      onClick={() => onOpenAllCalls?.({ language: item.language })}
                      className="w-full py-2 flex items-center justify-between gap-2 text-left hover:bg-[var(--mira-surface-muted)]/60 px-2 -mx-1 rounded-[8px] transition-colors"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className={`w-2 h-2 rounded-full shrink-0 ${dotColor}`} aria-hidden="true" />
                        <div className="min-w-0">
                          <div className="text-[13px] font-semibold text-[var(--mira-text)]">
                            {item.language}
                          </div>
                          <div className="text-[11px] text-[var(--mira-text-muted)] tabular-nums">
                            {item.count} calls ·{' '}
                            {item.medianDurationSec === null
                              ? '—'
                              : `${formatDuration(item.medianDurationSec)} median`}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0 tabular-nums">
                        <div className="text-right">
                          <div className="text-[13px] font-semibold text-[var(--mira-text)]">
                            {item.sharePct}%
                          </div>
                          <div className="text-[10.5px] font-medium text-[var(--mira-accent)]">
                            {item.verifiedRatePct}% verified
                          </div>
                        </div>
                        <ArrowRight className="w-3.5 h-3.5 text-[var(--mira-text-muted)]" strokeWidth={1.75} />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="pt-4 border-t border-[var(--mira-border)]">
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <CalendarDays className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.8} aria-hidden="true" />
                <h3 className="text-[13.5px] font-semibold text-[var(--mira-text)]">
                  Top caller intents
                </h3>
              </div>
              <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                {calls.length} logged calls
              </span>
            </div>

            <div className="space-y-2.5">
              {fullSummary.intentCategories.map((cat) => (
                <div key={cat.label}>
                  <div className="flex items-center justify-between text-[12.5px] mb-1">
                    <span className="font-medium text-[var(--mira-text)] truncate pr-2">
                      {cat.label}
                    </span>
                    <span className="text-[var(--mira-text-muted)] tabular-nums shrink-0">
                      {cat.count} ({cat.sharePct}%)
                    </span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-[var(--mira-surface-muted)] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[var(--mira-accent)] transition-all duration-300"
                      style={{ width: `${Math.max(8, cat.sharePct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* Row 3: Doctor & Clinic Desk Capacity (6 cols) + Resolution & Verification Funnel (6 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <section className={`${surfaceClass} xl:col-span-7 flex flex-col`}>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              <Stethoscope className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.8} aria-hidden="true" />
              <div>
                <h2 className="text-[15.5px] font-semibold text-[var(--mira-text)]">
                  Doctor &amp; clinic desk capacity
                </h2>
                <p className="text-[12px] text-[var(--mira-text-muted)]">
                  Verification pass rate and remaining open calendar slots per desk
                </p>
              </div>
            </div>

            <div
              className="inline-flex items-center p-1 rounded-[10px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)] self-start sm:self-auto"
              role="tablist"
              aria-label="Filter doctor performance by call language"
            >
              {(['all', 'Urdu', 'Bilingual', 'English', 'Unknown'] as const).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  role="tab"
                  aria-selected={deskLangFilter === lang}
                  onClick={() => setDeskLangFilter(lang)}
                  className={`px-2.5 py-1 text-[11.5px] font-semibold rounded-[7px] transition-colors whitespace-nowrap ${
                    deskLangFilter === lang
                      ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)]'
                      : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                  }`}
                >
                  {lang === 'all' ? 'All' : lang}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[12.5px]">
              <thead>
                <tr className="border-y border-[var(--mira-border)] text-[11px] font-bold uppercase tracking-[0.04em] text-[var(--mira-text-muted)] bg-[var(--mira-shell)]/70">
                  <th className="py-2 px-2.5">Doctor / Desk</th>
                  <th className="py-2 px-2 text-right">Calls</th>
                  <th className="py-2 px-2 text-right">Confirmed</th>
                  <th className="py-2 px-2 text-right">Recovered</th>
                  <th className="py-2 px-2 text-right">Callback</th>
                  <th className="py-2 px-2 text-right">Unresolved</th>
                  <th className="py-2 px-2.5 text-right">Verify rate</th>
                  <th className="py-2 px-2.5 text-right">Open slots</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--mira-border)] tabular-nums">
                {doctorDeskMetrics.map((row) => (
                  <tr key={row.doctor} className="hover:bg-[var(--mira-surface-muted)]/50 transition-colors">
                    <td className="py-2.5 px-2.5 font-semibold text-[var(--mira-text)] whitespace-nowrap">
                      {row.doctor}
                    </td>
                    <td className="py-2.5 px-2 text-right font-medium text-[var(--mira-text)]">
                      {row.calls}
                    </td>
                    <td className="py-2.5 px-2 text-right font-medium text-[var(--mira-accent)]">
                      {row.confirmed}
                    </td>
                    <td className="py-2.5 px-2 text-right font-medium text-[var(--mira-warning)]">
                      {row.recovered}
                    </td>
                    <td
                      className={`py-2.5 px-2 text-right font-medium ${
                        row.callback > 0 ? 'text-[var(--mira-danger)]' : 'text-[var(--mira-text-muted)]'
                      }`}
                    >
                      {row.callback}
                    </td>
                    <td className="py-2.5 px-2 text-right font-medium text-[var(--mira-text-muted)]">
                      {row.unresolved}
                    </td>
                    <td className="py-2.5 px-2.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <div className="w-12 h-1.5 rounded-full bg-[var(--mira-surface-muted)] overflow-hidden hidden sm:block">
                          <div
                            className={`h-full rounded-full ${
                              row.verifyRatePct === null
                                ? 'bg-[var(--mira-border-strong)]'
                                : row.verifyRatePct === 100
                                ? 'bg-[var(--mira-accent)]'
                                : row.verifyRatePct >= 50
                                  ? 'bg-[var(--mira-warning-fill)]'
                                  : 'bg-[var(--mira-danger-fill)]'
                            }`}
                            style={{ width: `${row.verifyRatePct ?? 0}%` }}
                          />
                        </div>
                        <span className="font-semibold text-[var(--mira-text)] w-9 text-right">
                          {row.verifyRatePct === null ? '—' : `${row.verifyRatePct}%`}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-2.5 text-right font-semibold text-[var(--mira-text)]">
                      {row.openSlots}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className={`${surfaceClass} xl:col-span-5 flex flex-col justify-between`}>
          <div>
            <h2 className="text-[15.5px] font-semibold text-[var(--mira-text)]">
              Call resolution pipeline
            </h2>
            <p className="text-[12px] text-[var(--mira-text-muted)] mt-0.5 mb-4">
            Verified outcomes and unresolved calls, kept separate from failures
            </p>

            <div className="space-y-3">
              {outcomeFunnel.map((item) => {
                const accentColor =
                  item.id === 'confirmed'
                    ? 'bg-[var(--mira-accent)]'
                    : item.id === 'recovered'
                      ? 'bg-[var(--mira-warning-fill)]'
                      : item.id === 'cancelled'
                        ? 'bg-sky-500'
                        : item.id === 'callback'
                          ? 'bg-[var(--mira-danger-fill)]'
                          : item.id === 'pending'
                            ? 'bg-sky-400'
                            : 'bg-slate-400';

                const textAccent =
                  item.id === 'confirmed'
                    ? 'text-[var(--mira-accent)]'
                    : item.id === 'recovered'
                      ? 'text-[var(--mira-warning)]'
                      : item.id === 'cancelled'
                        ? 'text-sky-700 dark:text-sky-300'
                        : item.id === 'callback'
                          ? 'text-[var(--mira-danger)]'
                          : 'text-[var(--mira-text-muted)]';

                return (
                  <div
                    key={item.id}
                    className="rounded-[14px] border border-[var(--mira-border)] bg-[var(--mira-shell)]/60 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13px] font-semibold text-[var(--mira-text)]">
                        {item.label}
                      </span>
                      <span className={`text-[12.5px] font-semibold tabular-nums ${textAccent}`}>
                        {item.count} ({item.sharePct}%)
                      </span>
                    </div>

                    <div className="mt-2 h-1.5 w-full rounded-full bg-[var(--mira-surface)] overflow-hidden">
                      <div
                        className={`h-full rounded-full ${accentColor} transition-all duration-300`}
                        style={{ width: `${Math.max(item.count > 0 ? 6 : 0, item.sharePct)}%` }}
                      />
                    </div>

                    <p className="mt-2 text-[11.5px] leading-relaxed text-[var(--mira-text-muted)]">
                      {item.description}
                    </p>
                    {item.sampleCallId && onInspectCall && (
                      <div className="mt-1.5 flex justify-end">
                        <button
                          type="button"
                          onClick={() => onInspectCall(item.sampleCallId!)}
                          className="text-[11.5px] font-semibold text-[var(--mira-accent)] hover:underline whitespace-nowrap"
                        >
                          Inspect {item.sampleCallId} →
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
