import { useEffect, useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CalendarDays,
  CheckCircle2,
  RotateCcw,
  AlertTriangle,
  XCircle,
  Clock3,
  CircleHelp,
  Search,
  ChevronLeft,
  ChevronRight,
  Phone,
} from 'lucide-react';
import type {
  CallLanguage,
  CallRecord,
  VerificationOutcome,
} from '../types/mira';
import { TODAY_ISO, TODAY_LABEL } from '../data/calendarData';
import {
  computeCallPeriodCounts,
  computeReceptionistStats,
  filterAndSortCalls,
  filterCallsByPeriod,
  formatCallRecencyLabel,
  formatCallWeekdayDateLabel,
  getMostRecentCallId,
  getReceptionistCallInfo,
  paginateRecords,
  type CallPeriodFilter,
  type CallSortField,
  type SortDirection,
} from '../utils/miraLogic';

interface RecentCallsTableProps {
  calls: CallRecord[];
  statusFilter: 'all' | VerificationOutcome;
  languageFilter: 'all' | CallLanguage;
  searchQuery: string;
  onStatusFilterChange: (val: 'all' | VerificationOutcome) => void;
  onLanguageFilterChange: (val: 'all' | CallLanguage) => void;
  onSearchQueryChange: (val: string) => void;
  onSelectCall: (callId: string) => void;
  onOpenAllCalls?: () => void;
  hideDuration?: boolean;
  compact?: boolean;
  showPeriodFilter?: boolean;
}

export function RecentCallsTable({
  calls,
  statusFilter,
  languageFilter,
  searchQuery,
  onStatusFilterChange,
  onLanguageFilterChange,
  onSearchQueryChange,
  onSelectCall,
  onOpenAllCalls,
  hideDuration = false,
  compact = false,
  showPeriodFilter = !compact,
}: RecentCallsTableProps) {
  const [periodFilter, setPeriodFilter] = useState<CallPeriodFilter>('monthly');
  const [sortField, setSortField] = useState<CallSortField>('time');
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc');
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(10);

  const activePeriod: CallPeriodFilter = showPeriodFilter ? periodFilter : 'today';

  const periodCounts = useMemo(
    () => computeCallPeriodCounts(calls, TODAY_ISO),
    [calls]
  );

  const periodScopedCalls = useMemo(
    () => filterCallsByPeriod(calls, activePeriod, TODAY_ISO),
    [calls, activePeriod]
  );

  const periodStats = useMemo(
    () => computeReceptionistStats(periodScopedCalls),
    [periodScopedCalls]
  );

  const sortedAndFiltered = useMemo(
    () =>
      filterAndSortCalls(periodScopedCalls, {
        search: searchQuery,
        status: statusFilter,
        language: languageFilter,
        sortField,
        sortDirection,
      }),
    [periodScopedCalls, searchQuery, statusFilter, languageFilter, sortField, sortDirection]
  );

  useEffect(() => {
    setCurrentPage(1);
  }, [activePeriod, statusFilter, languageFilter, searchQuery, sortField, sortDirection, pageSize]);

  const { pageItems: paginatedCalls, meta: pagination } = useMemo(
    () => paginateRecords(sortedAndFiltered, currentPage, pageSize),
    [sortedAndFiltered, currentPage, pageSize]
  );

  const toggleSort = (field: CallSortField) => {
    if (sortField === field) {
      setSortDirection((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDirection('desc');
    }
  };

  const periodTabs: Array<{ id: CallPeriodFilter; label: string; count: number }> = [
    { id: 'today', label: 'Today', count: periodCounts.today },
    { id: 'weekly', label: 'Weekly', count: periodCounts.weekly },
    { id: 'monthly', label: 'Monthly', count: periodCounts.monthly },
  ];

  const statusTabs: Array<{ id: 'all' | VerificationOutcome; label: string }> = [
    { id: 'all', label: 'All' },
    { id: 'verified', label: 'Confirmed' },
    { id: 'recovered', label: 'Rescheduled' },
    { id: 'failed', label: 'Callback' },
    { id: 'pending', label: 'In progress' },
    { id: 'unknown', label: 'Unknown' },
  ];

  const langOptions: Array<'all' | CallLanguage> = [
    'all',
    'Urdu',
    'English',
    'Bilingual',
    'Unknown',
  ];

  const cellPad = compact ? 'px-1.5 first:pl-2 last:pr-2' : 'px-3.5 first:pl-4 last:pr-4';
  const latestOverallId = useMemo(() => getMostRecentCallId(calls), [calls]);
  const latestOverallCall = useMemo(
    () => (latestOverallId ? calls.find((c) => c.id === latestOverallId) ?? null : null),
    [calls, latestOverallId]
  );

  const renderCallRow = (row: CallRecord, idx: number) => {
    const info = getReceptionistCallInfo(row);
    const isLatestOverall =
      row.id === latestOverallId && sortField === 'time' && sortDirection === 'desc';
    const isTodayCall = row.calendarDateIso === TODAY_ISO;
    const prevRow = idx > 0 ? paginatedCalls[idx - 1] : null;
    const startsPreviousDays =
      showPeriodFilter &&
      sortField === 'time' &&
      sortDirection === 'desc' &&
      !isTodayCall &&
      prevRow?.calendarDateIso === TODAY_ISO;

    const compactRecency = formatCallRecencyLabel(row, TODAY_ISO);
    const fullDateLabel = formatCallWeekdayDateLabel(row, TODAY_ISO);

    return (
      <tr
        key={row.id}
        onClick={() => onSelectCall(row.id)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            onSelectCall(row.id);
          }
        }}
        tabIndex={0}
        role="button"
        aria-label={`Inspect call ${row.id} for ${row.callerName}`}
        className={`group cursor-pointer transition-colors ${
          startsPreviousDays ? 'border-t-2 border-t-[var(--mira-border-strong)]/60' : ''
        } ${
          isLatestOverall
            ? 'bg-[var(--mira-accent-tint)]/25 hover:bg-[var(--mira-accent-tint)]/45'
            : 'hover:bg-[var(--mira-accent-tint)]/30'
        }`}
      >
        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle text-left`}>
          <div className={compact ? 'min-w-[126px] max-w-[164px]' : 'min-w-[180px] max-w-[240px]'}>
            <div className="flex items-center gap-2 text-left">
              {row.callerNameIsUrdu ? (
                <span
                  className={`font-urdu inline-block font-semibold text-[var(--mira-text)] ${
                    compact ? 'text-[13px] leading-[1.85]' : 'text-[14.5px] leading-[1.95]'
                  }`}
                  dir="rtl"
                  title={row.callerName}
                >
                  {row.callerName}
                </span>
              ) : (
                <span
                  className={`font-semibold text-[var(--mira-text)] truncate ${
                    compact ? 'text-[13px]' : 'text-[14px]'
                  }`}
                  title={row.callerName}
                >
                  {row.callerName}
                </span>
              )}
            </div>

            {compact ? (
              <div
                className="flex items-center gap-1.5 text-[11px] tabular-nums mt-0.5 whitespace-nowrap"
                title={`${row.phoneNumber} · ${row.id}`}
              >
                {isLatestOverall && (
                  <span className="inline-flex items-center px-1.5 py-[1px] rounded-[5px] bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] text-[9px] font-bold uppercase tracking-[0.04em] shrink-0">
                    Latest
                  </span>
                )}
                {row.source && (
                  <span className="inline-flex items-center px-1.5 py-[1px] rounded-[5px] bg-[var(--mira-surface-muted)] text-[var(--mira-text-muted)] text-[9px] font-bold uppercase tracking-[0.04em] shrink-0">
                    {row.source}
                  </span>
                )}
                <span className="font-medium text-[var(--mira-text)]/85">{row.phoneNumber}</span>
              </div>
            ) : (
              <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--mira-text-muted)] tabular-nums mt-0.5">
                {isLatestOverall && (
                  <span className="inline-flex items-center px-1.5 py-[1px] rounded-[5px] bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] text-[9px] font-bold uppercase tracking-[0.04em] shrink-0">
                    Latest
                  </span>
                )}
                <span className="font-mono-code text-[11.5px]">{row.id}</span>
                {row.source && (
                  <span className="inline-flex items-center px-1.5 py-[1px] rounded-[5px] bg-[var(--mira-surface-muted)] text-[var(--mira-text-muted)] text-[9px] font-bold uppercase tracking-[0.04em] shrink-0">
                    {row.source}
                  </span>
                )}
              </div>
            )}
          </div>
        </td>

        {!compact && (
          <td className={`py-3.5 ${cellPad} align-middle`}>
            <div className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--mira-text)] tabular-nums whitespace-nowrap">
              <Phone className="w-3.5 h-3.5 text-[var(--mira-accent)] shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>{row.phoneNumber}</span>
            </div>
          </td>
        )}

        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
          <span
            className={`text-[12.5px] font-semibold whitespace-nowrap ${
              row.language === 'Urdu'
                ? 'text-[var(--mira-accent)]'
                : row.language === 'Bilingual'
                  ? 'text-[var(--mira-warning)]'
                  : 'text-[var(--mira-text-muted)]'
            }`}
          >
            {row.language}
          </span>
        </td>

        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
          <div className={compact ? 'min-w-[96px] max-w-[138px]' : 'min-w-[155px]'}>
            <div
              className={`font-semibold text-[var(--mira-text)] ${
                compact ? 'text-[12.5px] truncate' : 'text-[13px] whitespace-nowrap'
              }`}
              title={row.intent}
            >
              {row.intent}
            </div>
            <div
              className={`text-[var(--mira-text-muted)] ${
                compact ? 'text-[11px] truncate' : 'text-[12px] whitespace-nowrap'
              }`}
              title={row.clinicDoctor}
            >
              {row.clinicDoctor}
            </div>
          </div>
        </td>

        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
          <div className={compact ? 'min-w-[88px] max-w-[122px]' : 'min-w-[145px]'}>
            <div
              className={`font-semibold ${
                info.tone === 'failed'
                  ? 'text-[var(--mira-danger)]'
                  : info.tone === 'recovered'
                    ? 'text-[var(--mira-warning)]'
                    : info.tone === 'pending' || info.tone === 'unknown'
                      ? 'text-[var(--mira-text-muted)]'
                    : 'text-[var(--mira-text)]'
              } ${compact ? 'text-[12.5px] truncate' : 'text-[13px] whitespace-nowrap'}`}
              title={row.slotAssigned ?? info.slotPrimary}
            >
              {info.slotPrimary}
            </div>
            <div
              className={`text-[var(--mira-text-muted)] ${
                compact ? 'text-[10.5px] truncate' : 'text-[11.5px] whitespace-nowrap'
              }`}
              title={info.slotDetail}
            >
              {info.slotDetail}
            </div>
          </div>
        </td>

        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
          {info.tone === 'verified' ? (
            <span
              className={`inline-flex items-center font-semibold text-[var(--mira-accent)] bg-[var(--mira-accent-tint)] border border-[var(--mira-accent-soft-border)] rounded-full whitespace-nowrap ${
                compact ? 'gap-1 text-[11px] px-2 py-0.5' : 'gap-1.5 text-[12px] px-2.5 py-1'
              }`}
            >
              <CheckCircle2 className="w-3 h-3 shrink-0" strokeWidth={2} />
              <span>{info.deskStatusLabel}</span>
            </span>
          ) : info.tone === 'recovered' ? (
            <span
              className={`inline-flex items-center font-semibold text-[var(--mira-warning)] bg-[var(--mira-warning-tint)] border border-[var(--mira-warning-border)] rounded-full whitespace-nowrap ${
                compact ? 'gap-1 text-[11px] px-2 py-0.5' : 'gap-1.5 text-[12px] px-2.5 py-1'
              }`}
            >
              <RotateCcw className="w-3 h-3 shrink-0" strokeWidth={2} />
              <span>{info.deskStatusLabel}</span>
            </span>
          ) : info.tone === 'cancelled' ? (
            <span
              className={`inline-flex items-center font-semibold text-sky-700 dark:text-sky-300 bg-sky-500/12 border border-sky-500/30 rounded-full whitespace-nowrap ${
                compact ? 'gap-1 text-[11px] px-2 py-0.5' : 'gap-1.5 text-[12px] px-2.5 py-1'
              }`}
            >
              <XCircle className="w-3 h-3 shrink-0" strokeWidth={2} />
              <span>{info.deskStatusLabel}</span>
            </span>
          ) : info.tone === 'pending' || info.tone === 'unknown' ? (
            <span
              className={`inline-flex items-center font-semibold text-[var(--mira-text-muted)] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)] rounded-full whitespace-nowrap ${
                compact ? 'gap-1 text-[11px] px-2 py-0.5' : 'gap-1.5 text-[12px] px-2.5 py-1'
              }`}
            >
              {info.tone === 'pending' ? (
                <Clock3 className="w-3 h-3 shrink-0" strokeWidth={2} />
              ) : (
                <CircleHelp className="w-3 h-3 shrink-0" strokeWidth={2} />
              )}
              <span>{info.deskStatusLabel}</span>
            </span>
          ) : (
            <span
              className={`inline-flex items-center font-semibold text-[var(--mira-danger)] bg-[var(--mira-danger-tint)] border border-[var(--mira-danger-border)] rounded-full whitespace-nowrap ${
                compact ? 'gap-1 text-[11px] px-2 py-0.5' : 'gap-1.5 text-[12px] px-2.5 py-1'
              }`}
            >
              <AlertTriangle className="w-3 h-3 shrink-0" strokeWidth={2} />
              <span>{info.deskStatusLabel}</span>
            </span>
          )}
        </td>

        {!hideDuration && (
          <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
            <span className="text-[13px] font-medium text-[var(--mira-text)] tabular-nums whitespace-nowrap">
              {row.durationLabel}
            </span>
          </td>
        )}

        <td className={`${compact ? 'py-3' : 'py-3.5'} ${cellPad} align-middle`}>
          <div className={`flex items-center justify-end ${compact ? 'gap-0.5' : 'gap-2.5'}`}>
            <div className="text-right">
              <div
                className={`font-semibold text-[var(--mira-text)] tabular-nums whitespace-nowrap ${
                  compact ? 'text-[11.5px]' : 'text-[13px]'
                }`}
              >
                {row.timeLabel}
              </div>
              <div
                className={`${compact ? 'text-[10.5px]' : 'text-[11.5px]'} whitespace-nowrap tabular-nums ${
                  isTodayCall
                    ? 'font-semibold text-[var(--mira-accent)]'
                    : 'text-[var(--mira-text-muted)]'
                }`}
              >
                {compact
                  ? isTodayCall
                    ? compactRecency.replace('Today · ', '')
                    : compactRecency
                  : fullDateLabel}
              </div>
            </div>
            <ChevronRight
              className={`text-[var(--mira-text-muted)] group-hover:text-[var(--mira-accent)] group-hover:translate-x-0.5 transition-all shrink-0 ${
                compact ? 'w-3.5 h-3.5' : 'w-4 h-4'
              }`}
              strokeWidth={1.75}
            />
          </div>
        </td>
      </tr>
    );
  };

  return (
    <section
      className={`bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5 ${
        compact ? 'h-full flex flex-col' : ''
      }`}
      aria-label={showPeriodFilter ? 'All calls' : 'Recent calls'}
    >
      {/* Period Switcher + Clean Unboxed Summary Strip (All calls full screen) */}
      {showPeriodFilter && (
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-4 mb-4 border-b border-[var(--mira-border)]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[var(--mira-text-muted)] mr-1">
              <CalendarDays className="w-3.5 h-3.5 text-[var(--mira-accent)]" strokeWidth={1.75} />
              <span>Track period:</span>
            </span>
            <div
              className="inline-flex items-center p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
              role="tablist"
              aria-label="Filter calls by Today, Weekly, or Monthly"
            >
              {periodTabs.map((tab) => {
                const active = periodFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setPeriodFilter(tab.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-[12px] font-semibold rounded-[9px] transition-colors whitespace-nowrap ${
                      active
                        ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] shadow-xs'
                        : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                    }`}
                  >
                    <span>{tab.label}</span>
                    <span
                      className={`text-[11px] tabular-nums ${
                        active ? 'text-[var(--mira-accent-fg)]/85' : 'text-[var(--mira-text-muted)]'
                      }`}
                    >
                      {tab.count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Clean unboxed inline period summary */}
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12.5px] tabular-nums">
            <span className="font-semibold text-[var(--mira-accent)]">
              {periodStats.confirmed} Confirmed
            </span>
            <span className="text-[var(--mira-border-strong)]" aria-hidden="true">·</span>
            <span className="font-semibold text-[var(--mira-warning)]">
              {periodStats.rescheduled} Rescheduled
            </span>
            <span className="text-[var(--mira-border-strong)]" aria-hidden="true">·</span>
            <span className="font-semibold text-sky-700 dark:text-sky-300">
              {periodStats.cancelled} Cancelled
            </span>
            <span className="text-[var(--mira-border-strong)]" aria-hidden="true">·</span>
            <span
              className={`font-semibold ${
                periodStats.needsCallback > 0
                  ? 'text-[var(--mira-danger)]'
                  : 'text-[var(--mira-text-muted)]'
              }`}
            >
              {periodStats.needsCallback} Needs callback
            </span>
            <span className="text-[var(--mira-border-strong)]" aria-hidden="true">·</span>
            <span className="text-[var(--mira-text-muted)]">
              {periodStats.inProgress} In progress
            </span>
            <span className="text-[var(--mira-border-strong)]" aria-hidden="true">·</span>
            <span className="text-[var(--mira-text-muted)]">
              {periodStats.outcomeUnknown} Outcome unknown
            </span>
          </div>
        </div>
      )}

      <div
        className={`flex flex-col gap-3 mb-4 ${
          compact ? '' : 'lg:flex-row lg:items-center justify-between'
        }`}
      >
        <div>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-baseline gap-2.5 flex-wrap">
              <h2 className="text-[16px] font-semibold text-[var(--mira-text)]">
                {showPeriodFilter
                  ? periodFilter === 'today'
                    ? "Today's calls"
                    : periodFilter === 'weekly'
                      ? 'Weekly call list'
                      : 'Monthly call list'
                  : "Today's recent calls"}
              </h2>
              <span className="text-[12px] font-semibold text-[var(--mira-accent)] tabular-nums">
                {!showPeriodFilter ? 'Today · ' : ''}
                {sortedAndFiltered.length} of {periodScopedCalls.length}
              </span>
            </div>
            {!showPeriodFilter && onOpenAllCalls && (
              <button
                type="button"
                onClick={onOpenAllCalls}
                className="text-[12px] font-semibold text-[var(--mira-accent)] hover:underline whitespace-nowrap shrink-0"
              >
                All calls ({calls.length}) →
              </button>
            )}
          </div>
          <p className="text-[12px] text-[var(--mira-text-muted)] mt-0.5">
            {sortField === 'time' && sortDirection === 'desc'
              ? `Newest first · Latest call ${latestOverallCall ? `${formatCallRecencyLabel(latestOverallCall, TODAY_ISO).replace('Today · ', '')} (${latestOverallCall.timeLabel})` : 'at top'}`
              : sortField === 'time'
                ? 'Oldest first — select any call to view transcript & desk action'
                : 'Sorted by desk status — select any call to view transcript & desk action'}
          </p>
        </div>

        <div className="flex flex-wrap xl:flex-nowrap items-center gap-2">
          {/* Status filter segmented control */}
          <div
            className="inline-flex items-center p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
            role="group"
            aria-label="Filter calls by desk status"
          >
            {statusTabs.map((tab) => {
              const active = statusFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onStatusFilterChange(tab.id)}
                  className={`px-2.5 py-1.5 text-[12px] font-semibold rounded-[9px] transition-colors whitespace-nowrap shrink-0 ${
                    active
                      ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] shadow-xs'
                      : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Language select */}
          <label className="sr-only" htmlFor="calls-lang-filter">
            Filter by language
          </label>
          <select
            id="calls-lang-filter"
            value={languageFilter}
            onChange={(e) => onLanguageFilterChange(e.target.value as 'all' | CallLanguage)}
            className="h-9 px-2.5 rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] font-medium text-[var(--mira-text)] focus:bg-[var(--mira-surface)] shrink-0"
          >
            {langOptions.map((opt) => (
              <option key={opt} value={opt}>
                {opt === 'all' ? 'All languages' : opt}
              </option>
            ))}
          </select>

          {/* Inline search */}
          <div className={`relative ${compact ? 'flex-1 min-w-[160px]' : 'shrink-0'}`}>
            <Search
              className="w-3.5 h-3.5 text-[var(--mira-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              strokeWidth={1.5}
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchQueryChange(e.target.value)}
              placeholder="Search caller, phone, doctor..."
              aria-label="Filter calls"
              className={`h-9 pl-8 pr-3 rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] text-[var(--mira-text)] placeholder-[var(--mira-text-muted)] focus:bg-[var(--mira-surface)] ${
                compact ? 'w-full' : 'w-[205px]'
              }`}
            />
          </div>
        </div>
      </div>

      {sortedAndFiltered.length === 0 ? (
        <div className="py-12 px-4 text-center rounded-[14px] border border-dashed border-[var(--mira-border)] bg-[var(--mira-shell)]">
          <p className="text-[14px] font-medium text-[var(--mira-text)]">
            No calls match the active filters
          </p>
          <p className="text-[13px] text-[var(--mira-text-muted)] mt-1">
            Reset the status, language, or search filter to view calls in this period.
          </p>
          <button
            type="button"
            onClick={() => {
              onStatusFilterChange('all');
              onLanguageFilterChange('all');
              onSearchQueryChange('');
            }}
            className="mt-4 px-4 py-2 rounded-full bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] text-[13px] font-medium hover:bg-[var(--mira-accent-hover)] transition-colors"
          >
            Clear filters
          </button>
        </div>
      ) : (
        <div className="overflow-x-auto flex-1">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr
                className={`bg-[var(--mira-accent-tint)]/45 border-y border-[var(--mira-accent-soft-border)]/70 font-bold uppercase text-[var(--mira-text)] ${
                  compact ? 'text-[10.5px] tracking-[0.03em]' : 'text-[11px] tracking-[0.04em]'
                }`}
              >
                <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>Caller</th>
                {!compact && <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>Phone</th>}
                <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>Language</th>
                <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>Visit</th>
                <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>Appointment</th>
                <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>
                  <button
                    type="button"
                    onClick={() => toggleSort('status')}
                    className={`inline-flex items-center gap-1 uppercase tracking-[0.04em] font-bold transition-colors ${
                      sortField === 'status'
                        ? 'text-[var(--mira-accent)]'
                        : 'text-[var(--mira-text)] hover:text-[var(--mira-accent)]'
                    }`}
                  >
                    <span>Desk status</span>
                    {sortField === 'status' ? (
                      sortDirection === 'desc' ? (
                        <ArrowDown className="w-3 h-3" strokeWidth={2.25} />
                      ) : (
                        <ArrowUp className="w-3 h-3" strokeWidth={2.25} />
                      )
                    ) : (
                      <ArrowUpDown className="w-3 h-3 opacity-70" strokeWidth={1.75} />
                    )}
                  </button>
                </th>
                {!hideDuration && (
                  <th className={`py-2.5 ${cellPad} whitespace-nowrap`}>
                    <button
                      type="button"
                      onClick={() => toggleSort('duration')}
                      className={`inline-flex items-center gap-1 uppercase tracking-[0.04em] font-bold transition-colors ${
                        sortField === 'duration'
                          ? 'text-[var(--mira-accent)]'
                          : 'text-[var(--mira-text)] hover:text-[var(--mira-accent)]'
                      }`}
                    >
                      <span>Duration</span>
                      {sortField === 'duration' ? (
                        sortDirection === 'desc' ? (
                          <ArrowDown className="w-3 h-3" strokeWidth={2.25} />
                        ) : (
                          <ArrowUp className="w-3 h-3" strokeWidth={2.25} />
                        )
                      ) : (
                        <ArrowUpDown className="w-3 h-3 opacity-70" strokeWidth={1.75} />
                      )}
                    </button>
                  </th>
                )}
                <th className={`py-2.5 ${cellPad} text-right whitespace-nowrap`}>
                  <button
                    type="button"
                    onClick={() => toggleSort('time')}
                    className={`inline-flex items-center gap-1 ml-auto uppercase tracking-[0.04em] font-bold transition-colors ${
                      sortField === 'time'
                        ? 'text-[var(--mira-accent)]'
                        : 'text-[var(--mira-text)] hover:text-[var(--mira-accent)]'
                    }`}
                  >
                    <span>{compact ? 'Time' : 'Date & Time'}</span>
                    {sortField === 'time' ? (
                      sortDirection === 'desc' ? (
                        <ArrowDown className="w-3 h-3" strokeWidth={2.25} />
                      ) : (
                        <ArrowUp className="w-3 h-3" strokeWidth={2.25} />
                      )
                    ) : (
                      <ArrowUpDown className="w-3 h-3 opacity-70" strokeWidth={1.75} />
                    )}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--mira-border)]">
              {paginatedCalls.map((row, idx) => renderCallRow(row, idx))}
            </tbody>
          </table>

          {/* Pagination Bar: always shown on All calls, or on Overview if calls exceed pageSize */}
          {(showPeriodFilter || sortedAndFiltered.length > pageSize) && (
            <div
              className="mt-4 pt-3.5 border-t border-[var(--mira-border)] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-[12.5px]"
              data-testid="calls-pagination"
            >
              <div className="flex flex-wrap items-center gap-3 text-[var(--mira-text-muted)] tabular-nums">
                <span>
                  Showing{' '}
                  <strong className="font-semibold text-[var(--mira-text)]">
                    {pagination.rangeStart}–{pagination.rangeEnd}
                  </strong>{' '}
                  of{' '}
                  <strong className="font-semibold text-[var(--mira-text)]">
                    {pagination.totalItems}
                  </strong>{' '}
                  {pagination.totalItems === 1 ? 'call' : 'calls'}
                </span>

                {showPeriodFilter && (
                  <label className="inline-flex items-center gap-1.5 text-[12px]">
                    <span>Rows:</span>
                    <select
                      aria-label="Rows per page"
                      value={pageSize}
                      onChange={(e) => setPageSize(Number(e.target.value))}
                      className="h-8 px-2 rounded-[9px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] font-semibold text-[var(--mira-text)] focus:bg-[var(--mira-surface)]"
                    >
                      {[10, 25, 50].map((size) => (
                        <option key={size} value={size}>
                          {size} / page
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>

              <nav className="flex items-center gap-1.5" aria-label="Call list pagination">
                <button
                  type="button"
                  disabled={!pagination.hasPrev}
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 h-8 px-2.5 rounded-[9px] border border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-surface-muted)] disabled:opacity-40 disabled:hover:bg-[var(--mira-surface)] text-[12px] font-semibold text-[var(--mira-text)] transition-colors whitespace-nowrap"
                >
                  <ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Previous</span>
                </button>

                <div className="inline-flex items-center gap-1">
                  {pagination.pageNumbers.map((item, i) =>
                    item === 'ellipsis' ? (
                      <span
                        key={`ellipsis-${i}`}
                        className="px-1.5 text-[12px] text-[var(--mira-text-muted)]"
                        aria-hidden="true"
                      >
                        …
                      </span>
                    ) : (
                      <button
                        key={item}
                        type="button"
                        onClick={() => setCurrentPage(item)}
                        aria-current={item === pagination.currentPage ? 'page' : undefined}
                        aria-label={`Page ${item}`}
                        className={`min-w-[32px] h-8 px-2 rounded-[9px] text-[12px] font-semibold tabular-nums transition-colors ${
                          item === pagination.currentPage
                            ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] shadow-xs'
                            : 'border border-[var(--mira-border)] bg-[var(--mira-surface)] text-[var(--mira-text-muted)] hover:text-[var(--mira-text)] hover:bg-[var(--mira-surface-muted)]'
                        }`}
                      >
                        {item}
                      </button>
                    )
                  )}
                </div>

                <button
                  type="button"
                  disabled={!pagination.hasNext}
                  onClick={() => setCurrentPage((p) => Math.min(pagination.totalPages, p + 1))}
                  className="inline-flex items-center gap-1 h-8 px-2.5 rounded-[9px] border border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-surface-muted)] disabled:opacity-40 disabled:hover:bg-[var(--mira-surface)] text-[12px] font-semibold text-[var(--mira-text)] transition-colors whitespace-nowrap"
                >
                  <span>Next</span>
                  <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.75} />
                </button>
              </nav>
            </div>
          )}
        </div>
      )}

      {compact && onOpenAllCalls && (
        <div className="mt-auto pt-3 border-t border-[var(--mira-border)] flex flex-wrap items-center justify-between gap-2 text-[12px]">
          <span className="text-[var(--mira-text-muted)]">
            Showing today’s calls only · {TODAY_LABEL}
          </span>
          <button
            type="button"
            onClick={onOpenAllCalls}
            className="font-semibold text-[var(--mira-accent)] hover:underline whitespace-nowrap"
          >
            View full weekly & monthly list in All calls ({calls.length}) →
          </button>
        </div>
      )}
    </section>
  );
}
