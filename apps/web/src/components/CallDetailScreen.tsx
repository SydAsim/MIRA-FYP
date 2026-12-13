import { useEffect, useMemo, useState } from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  ArrowLeft,
  Calendar,
  Phone,
  Stethoscope,
  Clock,
  Globe,
  ArrowUpRight,
  Search,
  ChevronLeft,
  ChevronRight,
  Users,
  X,
  ShieldCheck,
  User,
  Copy,
  Check,
  Clock3,
  CircleHelp,
} from 'lucide-react';
import type { CallRecord, StateStage, VerificationOutcome } from '../types/mira';
import {
  filterAndSortCalls,
  formatDuration,
  getPlainStageNote,
} from '../utils/miraLogic';
import { VerificationTraceStrip } from './VerificationTraceStrip';

interface CallDetailScreenProps {
  calls: CallRecord[];
  selectedCallId: string;
  onSelectCall: (callId: string) => void;
  onBackToOverview: () => void;
  onOpenInCalendar: (dateIso: string) => void;
}

const WAVEFORM_BARS = [
  0.28, 0.45, 0.72, 0.9, 0.64, 0.35, 0.52, 0.84, 0.77, 0.41, 0.25, 0.61, 0.88, 0.94,
  0.55, 0.38, 0.49, 0.73, 0.62, 0.29, 0.44, 0.81, 0.68, 0.37, 0.54, 0.86, 0.71, 0.42,
  0.31, 0.65, 0.79, 0.48, 0.33, 0.57, 0.74, 0.39,
];

const STATUS_FILTERS: Array<{
  id: 'all' | VerificationOutcome;
  label: string;
}> = [
  { id: 'all', label: 'All' },
  { id: 'verified', label: 'Verified' },
  { id: 'recovered', label: 'Recovered' },
  { id: 'failed', label: 'Failed' },
  { id: 'pending', label: 'In progress' },
  { id: 'unknown', label: 'Unknown' },
];

export function CallDetailScreen({
  calls,
  selectedCallId,
  onSelectCall,
  onBackToOverview,
  onOpenInCalendar,
}: CallDetailScreenProps) {
  const call = calls.find((c) => c.id === selectedCallId) ?? calls[0];
  const hasRecoverStep = call?.steps.some((step) => step.status === 'recovered') ?? false;
  const [selectedStage, setSelectedStage] = useState<StateStage>('Verify');
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentSec, setCurrentSec] = useState(0);

  // Patient call directory state
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | VerificationOutcome>('all');
  const [mobileListOpen, setMobileListOpen] = useState(false);
  const [copiedPhone, setCopiedPhone] = useState(false);
  const playbackDurationSec = call?.durationSec ?? 0;

  const filteredCalls = useMemo(
    () =>
      filterAndSortCalls(calls, {
        search: searchQuery,
        status: statusFilter,
        language: 'all',
        sortField: 'time',
        sortDirection: 'desc',
      }),
    [calls, searchQuery, statusFilter]
  );

  // Step Prev/Next across filtered list when current call is in it, otherwise full list
  const navPool = filteredCalls.some((c) => c.id === call.id)
    ? filteredCalls
    : calls;
  const currentIdx = navPool.findIndex((c) => c.id === call.id);
  const prevCall = currentIdx > 0 ? navPool[currentIdx - 1] : null;
  const nextCall =
    currentIdx >= 0 && currentIdx < navPool.length - 1
      ? navPool[currentIdx + 1]
      : null;

  useEffect(() => {
    if (!call) {
      setIsPlaying(false);
      setCurrentSec(0);
      return;
    }
    setIsPlaying(false);
    setCurrentSec(0);
    setCopiedPhone(false);
    setSelectedStage(hasRecoverStep ? 'Recover' : 'Verify');
  }, [call?.id, hasRecoverStep]);

  useEffect(() => {
    if (!isPlaying || !call) return;
    const timer = window.setInterval(() => {
      setCurrentSec((prev) => {
        if (prev + 1 >= playbackDurationSec) {
          setIsPlaying(false);
          return playbackDurationSec;
        }
        return prev + 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isPlaying, playbackDurationSec]);

  if (!call) {
    return (
      <section
        className="rounded-[20px] border border-[var(--mira-border)] bg-[var(--mira-surface)] p-8 text-center"
        aria-label="Call details"
      >
        <h2 className="text-[16px] font-semibold text-[var(--mira-text)]">
          No call selected
        </h2>
        <p className="mt-1 text-[13px] text-[var(--mira-text-muted)]">
          Persisted call details will appear here when a call is available.
        </p>
        <button
          type="button"
          onClick={onBackToOverview}
          className="mt-4 rounded-full bg-[var(--mira-accent)] px-4 py-2 text-[12px] font-medium text-[var(--mira-accent-fg)]"
        >
          Back to overview
        </button>
      </section>
    );
  }

  const activeStep =
    call.steps.find((s) => s.stage === selectedStage) ?? call.steps[0];
  const progressRatio =
    playbackDurationSec > 0 ? currentSec / playbackDurationSec : 0;
  const hasDemoAudio = call.source !== 'live';
  const plainStepNote = getPlainStageNote(activeStep, call);

  const handlePickPatient = (callId: string) => {
    onSelectCall(callId);
    setMobileListOpen(false);
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
      {/* Left Column: Searchable Patient Call Directory */}
      <aside
        className="xl:col-span-4 bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-4 space-y-3 xl:sticky xl:top-4"
        aria-label="Patient calls directory"
        data-testid="patient-call-browser"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.75} />
            <h2 className="text-[15px] font-medium text-[var(--mira-text)]">
              Patient calls
            </h2>
            <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
              ({filteredCalls.length} of {calls.length})
            </span>
          </div>

          <button
            type="button"
            onClick={() => setMobileListOpen((v) => !v)}
            className="xl:hidden px-3 py-1 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] font-medium text-[var(--mira-text)]"
          >
            {mobileListOpen ? 'Hide list' : 'Browse patients'}
          </button>
        </div>

        <div className={`${mobileListOpen ? 'block' : 'hidden'} xl:block space-y-3`}>
          {/* Search by patient name, phone, doctor, or ID */}
          <div className="relative">
            <Search
              className="w-3.5 h-3.5 text-[var(--mira-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              strokeWidth={1.75}
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search patient name, phone, doctor..."
              aria-label="Search patient calls"
              className="w-full h-9 pl-8 pr-8 rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)] placeholder-[var(--mira-text-muted)] focus:outline-none focus:border-[var(--mira-accent)] focus:bg-[var(--mira-surface)] transition-colors"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear patient search"
                className="w-6 h-6 rounded-full flex items-center justify-center text-[var(--mira-text-muted)] hover:text-[var(--mira-text)] absolute right-1.5 top-1/2 -translate-y-1/2"
              >
                <X className="w-3.5 h-3.5" strokeWidth={1.75} />
              </button>
            )}
          </div>

          {/* Outcome Filter Tabs */}
          <div
            className="grid grid-cols-3 sm:grid-cols-6 gap-1 p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
            role="group"
            aria-label="Filter patient calls by status"
          >
            {STATUS_FILTERS.map((f) => {
              const active = statusFilter === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setStatusFilter(f.id)}
                  className={`py-1.5 px-2 rounded-[9px] text-[12px] font-medium transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-[var(--mira-surface)] text-[var(--mira-text)] shadow-xs'
                      : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>

          {/* Scrollable Patient Cards */}
          {filteredCalls.length === 0 ? (
            <div className="rounded-[14px] border border-dashed border-[var(--mira-border-subtle)] p-5 text-center space-y-2">
              <p className="text-[13px] text-[var(--mira-text-muted)]">
                No patient calls match your search.
              </p>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setStatusFilter('all');
                }}
                className="px-3 py-1.5 rounded-full bg-[var(--mira-surface-muted)] hover:bg-[var(--mira-border)] text-[12px] font-medium text-[var(--mira-text)]"
              >
                Reset filters
              </button>
            </div>
          ) : (
            <div className="space-y-2 max-h-[680px] overflow-y-auto pr-0.5">
              {filteredCalls.map((item) => {
                const isSelected = item.id === call.id;
                const statusTextClass =
                  item.verifiedStatus === 'verified'
                    ? 'text-[var(--mira-accent)]'
                    : item.verifiedStatus === 'recovered'
                      ? 'text-[var(--mira-warning)]'
                      : item.verifiedStatus === 'failed'
                        ? 'text-[var(--mira-danger)]'
                        : 'text-[var(--mira-text-muted)]';
                const shortStatus: Record<VerificationOutcome, string> = {
                  verified: 'Verified',
                  recovered: 'Recovered',
                  failed: 'Failed',
                  pending: 'In progress',
                  unknown: 'Unknown',
                };

                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handlePickPatient(item.id)}
                    aria-current={isSelected ? 'true' : undefined}
                    className={`w-full text-left rounded-[14px] border p-3 transition-all cursor-pointer ${
                      isSelected
                        ? 'border-[var(--mira-accent)] border-l-[3px] bg-[var(--mira-accent-tint)]/45 shadow-xs'
                        : 'border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-shell)] hover:border-[var(--mira-border-strong)]'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span
                        className={`text-[14px] font-medium text-[var(--mira-text)] ${
                          item.callerNameIsUrdu
                            ? 'font-urdu leading-[2.0] py-0.5'
                            : 'truncate'
                        }`}
                        dir={item.callerNameIsUrdu ? 'rtl' : 'ltr'}
                      >
                        {item.callerName}
                      </span>
                      <span
                        className={`text-[11px] font-medium shrink-0 mt-0.5 ${statusTextClass}`}
                      >
                        {shortStatus[item.verifiedStatus]}
                      </span>
                    </div>

                    <div className="mt-1 flex items-center justify-between gap-2 text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                      <span className="truncate">{item.clinicDoctor}</span>
                      <span className="shrink-0">
                        {item.callDayLabel.slice(0, 3)} · {item.timeLabel}
                      </span>
                    </div>

                    <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-[var(--mira-text-muted)] tabular-nums">
                      <span className="truncate">{item.intent}</span>
                      <span className="shrink-0 font-medium text-[var(--mira-text)]/80">{item.phoneNumber}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </aside>

      {/* Right Column: Selected Patient Detail */}
      <div className="xl:col-span-8 space-y-4 min-w-0">
        {/* Selected Patient Header + Prev/Next Stepper */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={onBackToOverview}
              className="w-9 h-9 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-hover)] flex items-center justify-center text-[var(--mira-text)] shrink-0"
              aria-label="Back to Overview"
            >
              <ArrowLeft className="w-4 h-4" strokeWidth={1.5} />
            </button>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono-code text-[12px] font-medium text-[var(--mira-text-muted)]">
                  {call.id}
                </span>
                <span className="rounded-full border border-[var(--mira-border)] bg-[var(--mira-surface-muted)] px-2 py-0.5 text-[10px] font-bold uppercase text-[var(--mira-text-muted)]">
                  {call.source ?? 'demo'}
                </span>
                <h2
                  className={`text-[18px] font-medium text-[var(--mira-text)] ${
                    call.callerNameIsUrdu ? 'font-urdu leading-[1.8]' : ''
                  }`}
                  dir={call.callerNameIsUrdu ? 'rtl' : 'ltr'}
                >
                  {call.callerName}
                </h2>
              </div>
              <p className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                {call.callDayLabel}, {call.callDateLabel} · {call.timeLabel} ·{' '}
                <span className="font-medium text-[var(--mira-text)]">{call.phoneNumber}</span> · {call.clinicDoctor}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap shrink-0">
            {/* Prev / Next Patient Call Stepper */}
            <div
              className="inline-flex items-center h-9 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] p-0.5"
              role="group"
              aria-label="Browse previous or next patient call"
            >
              <button
                type="button"
                disabled={!prevCall}
                onClick={() => prevCall && onSelectCall(prevCall.id)}
                aria-label="Previous patient call"
                title={prevCall ? `Previous: ${prevCall.callerName}` : 'First call'}
                className="w-7 h-7 rounded-full flex items-center justify-center text-[var(--mira-text)] hover:bg-[var(--mira-surface)] disabled:opacity-35 disabled:hover:bg-transparent transition-colors"
              >
                <ChevronLeft className="w-4 h-4" strokeWidth={1.75} />
              </button>
              <span className="px-2 text-[12px] font-medium text-[var(--mira-text-muted)] tabular-nums whitespace-nowrap">
                {currentIdx >= 0 ? `${currentIdx + 1} / ${navPool.length}` : `${calls.length}`}
              </span>
              <button
                type="button"
                disabled={!nextCall}
                onClick={() => nextCall && onSelectCall(nextCall.id)}
                aria-label="Next patient call"
                title={nextCall ? `Next: ${nextCall.callerName}` : 'Last call'}
                className="w-7 h-7 rounded-full flex items-center justify-center text-[var(--mira-text)] hover:bg-[var(--mira-surface)] disabled:opacity-35 disabled:hover:bg-transparent transition-colors"
              >
                <ChevronRight className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </div>

            {call.verifiedStatus === 'verified' ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] text-[12px] font-medium">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>{call.verifiedLabel}</span>
              </span>
            ) : call.verifiedStatus === 'recovered' ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--mira-warning-tint)] text-[var(--mira-warning)] text-[12px] font-medium">
                <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>{call.verifiedLabel}</span>
              </span>
            ) : call.verifiedStatus === 'pending' || call.verifiedStatus === 'unknown' ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--mira-surface-muted)] text-[var(--mira-text-muted)] text-[12px] font-medium">
                {call.verifiedStatus === 'pending' ? (
                  <Clock3 className="w-3.5 h-3.5" strokeWidth={1.75} />
                ) : (
                  <CircleHelp className="w-3.5 h-3.5" strokeWidth={1.75} />
                )}
                <span>{call.verifiedLabel}</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--mira-danger-tint)] text-[var(--mira-danger)] text-[12px] font-medium">
                <AlertTriangle className="w-3.5 h-3.5" strokeWidth={1.75} />
                <span>{call.verifiedLabel}</span>
              </span>
            )}
          </div>
        </div>

        {/* Clinic Call & Appointment Details */}
        <section
          className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5 space-y-4"
          aria-label="Call and appointment summary"
          data-testid="call-clinic-summary"
        >
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="w-8 h-8 rounded-full bg-[var(--mira-surface-muted)] border border-[var(--mira-border)] flex items-center justify-center text-[var(--mira-accent)] shrink-0">
                <Stethoscope className="w-4 h-4" strokeWidth={1.5} />
              </span>
              <div>
                <h3 className="text-[15px] font-medium text-[var(--mira-text)]">
                  Call &amp; appointment details
                </h3>
                <p className="text-[12px] text-[var(--mira-text-muted)]">
                  Patient contact, call timing, doctor, and scheduled clinic slot
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={() => onOpenInCalendar(call.calendarDateIso)}
              className="h-9 px-4 rounded-full bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[12px] font-medium inline-flex items-center justify-center gap-1.5 transition-colors whitespace-nowrap shrink-0 self-start sm:self-auto"
            >
              <Calendar className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>View in Calendar</span>
              <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.75} />
            </button>
          </div>

          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 divide-y sm:divide-y-0 text-[13px] border-t border-[var(--mira-border)] pt-2">
            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="text-[var(--mira-text-muted)] shrink-0">Patient</dt>
              <dd
                className={`font-medium text-[var(--mira-text)] text-right ${
                  call.callerNameIsUrdu ? 'font-urdu text-[15px] leading-[2.0]' : ''
                }`}
                dir={call.callerNameIsUrdu ? 'rtl' : 'ltr'}
              >
                {call.callerName}
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="inline-flex items-center gap-1.5 text-[var(--mira-text-muted)] shrink-0">
                <Phone className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Phone number</span>
              </dt>
              <dd className="flex items-center gap-2 font-medium text-[var(--mira-text)] tabular-nums">
                <span>{call.phoneNumber}</span>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(call.phoneNumber).catch(() => {});
                    setCopiedPhone(true);
                    window.setTimeout(() => setCopiedPhone(false), 1800);
                  }}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[7px] border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-muted)] text-[11px] font-medium text-[var(--mira-text-muted)] hover:text-[var(--mira-text)] transition-colors"
                  aria-label={`Copy phone number ${call.phoneNumber}`}
                >
                  {copiedPhone ? (
                    <>
                      <Check className="w-3 h-3 text-[var(--mira-accent)]" strokeWidth={2} />
                      <span className="text-[var(--mira-accent)]">Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3 h-3" strokeWidth={1.75} />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="inline-flex items-center gap-1.5 text-[var(--mira-text-muted)] shrink-0">
                <Calendar className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Called on</span>
              </dt>
              <dd className="font-medium text-[var(--mira-text)] tabular-nums text-right">
                {call.callDayLabel}, {call.callDateLabel}
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="inline-flex items-center gap-1.5 text-[var(--mira-text-muted)] shrink-0">
                <Clock className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Time &amp; duration</span>
              </dt>
              <dd className="font-medium text-[var(--mira-text)] tabular-nums text-right">
                {call.timeLabel} · {call.durationLabel}
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="inline-flex items-center gap-1.5 text-[var(--mira-text-muted)] shrink-0">
                <Globe className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Language</span>
              </dt>
              <dd className="font-medium text-[var(--mira-text)]">{call.language}</dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b border-[var(--mira-border)]">
              <dt className="text-[var(--mira-text-muted)] shrink-0">Doctor / Desk</dt>
              <dd className="font-medium text-[var(--mira-text)] text-right">
                {call.clinicDoctor}
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4 border-b sm:border-b-0 border-[var(--mira-border)]">
              <dt className="text-[var(--mira-text-muted)] shrink-0">Reason</dt>
              <dd className="font-medium text-[var(--mira-text)] text-right">
                {call.intent}
              </dd>
            </div>

            <div className="py-2.5 flex items-center justify-between gap-4">
              <dt className="text-[var(--mira-text-muted)] shrink-0">Appointment slot</dt>
              <dd className="font-medium text-[var(--mira-text)] tabular-nums text-right">
                {call.slotAssigned ??
                  (call.verifiedStatus === 'pending'
                    ? 'No appointment slot assigned yet'
                    : call.verifiedStatus === 'unknown'
                      ? 'No verified appointment slot'
                      : call.verifiedStatus === 'failed'
                        ? 'Pending front-desk callback'
                        : 'No slot booked')}
              </dd>
            </div>
          </dl>

          {/* Plain-language outcome note */}
          <div
            className={`rounded-[14px] border p-3.5 text-[12.5px] leading-relaxed ${
              call.verifiedStatus === 'verified'
                ? 'border-[var(--mira-accent-border)] bg-[var(--mira-accent-tint)]/55 text-[var(--mira-text)]'
                : call.verifiedStatus === 'recovered'
                  ? 'border-[var(--mira-warning-border)] bg-[var(--mira-warning-tint)]/65 text-[var(--mira-text)]'
                  : call.verifiedStatus === 'failed'
                    ? 'border-[var(--mira-danger-border)] bg-[var(--mira-danger-tint)]/65 text-[var(--mira-text)]'
                    : 'border-[var(--mira-border)] bg-[var(--mira-surface-muted)] text-[var(--mira-text)]'
            }`}
          >
            <span
              className={`font-medium mr-1.5 ${
                call.verifiedStatus === 'verified'
                  ? 'text-[var(--mira-accent)]'
                  : call.verifiedStatus === 'recovered'
                    ? 'text-[var(--mira-warning)]'
                    : call.verifiedStatus === 'failed'
                      ? 'text-[var(--mira-danger)]'
                      : 'text-[var(--mira-text-muted)]'
              }`}
            >
              {call.verifiedLabel}:
            </span>
            <span>{call.outcomeSummary}</span>
          </div>
        </section>

        {/* Audio player + Clean Booking Progress */}
        <section className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5 space-y-5">
          {hasDemoAudio ? (
            <div className="flex flex-col sm:flex-row sm:items-center gap-4 pb-5 border-b border-[var(--mira-border)]">
            <div className="flex items-center gap-3 shrink-0">
              <button
                type="button"
                onClick={() => {
                  if (currentSec >= playbackDurationSec) setCurrentSec(0);
                  setIsPlaying((p) => !p);
                }}
                className="w-10 h-10 rounded-full bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] flex items-center justify-center transition-colors"
                aria-label={isPlaying ? 'Pause call recording' : 'Play call recording'}
              >
                {isPlaying ? (
                  <Pause className="w-4 h-4" strokeWidth={1.75} />
                ) : (
                  <Play className="w-4 h-4 ml-0.5" strokeWidth={1.75} />
                )}
              </button>
              <div>
                <div className="text-[13px] font-medium text-[var(--mira-text)]">
                  Demo playback simulation
                </div>
                <div className="text-[12px] text-[var(--mira-text-muted)]">
                  Placeholder only · no audio recording
                </div>
                <div className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                  {formatDuration(currentSec)} / {call.durationLabel}
                </div>
              </div>
            </div>

            <div
              className="flex-1 flex items-center gap-1 h-10 px-2 rounded-[12px] bg-[var(--mira-shell)] border border-[var(--mira-border)] cursor-pointer"
              role="slider"
              tabIndex={0}
              aria-label="Audio playback timeline"
              aria-valuemin={0}
              aria-valuemax={playbackDurationSec}
              aria-valuenow={currentSec}
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                setCurrentSec(Math.round(ratio * playbackDurationSec));
              }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowRight') {
                  setCurrentSec((s) => Math.min(playbackDurationSec, s + 5));
                } else if (e.key === 'ArrowLeft') {
                  setCurrentSec((s) => Math.max(0, s - 5));
                }
              }}
            >
              {WAVEFORM_BARS.map((height, idx) => {
                const barRatio = idx / WAVEFORM_BARS.length;
                const isPast = barRatio <= progressRatio;
                return (
                  <div
                    key={idx}
                    className={`flex-1 rounded-full transition-colors ${
                      isPast ? 'bg-[var(--mira-accent)]' : 'bg-[var(--mira-border-subtle)]'
                    }`}
                    style={{ height: `${Math.round(height * 28)}px` }}
                  />
                );
              })}
            </div>
          </div>
          ) : (
            <div className="rounded-[14px] border border-[var(--mira-border)] bg-[var(--mira-surface-muted)] px-4 py-3 text-[12.5px] text-[var(--mira-text-muted)]">
              No call audio recording is stored. The persisted transcript and
              workflow timeline are shown below.
            </div>
          )}

          {/* Interactive 6-Stage Progress + Plain-English Step Note */}
          <div>
            <div className="flex items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-[15px] font-medium text-[var(--mira-text)]">
                  Booking progress
                </h3>
                <p className="text-[12px] text-[var(--mira-text-muted)]">
                  Select any step to read what happened during the call
                </p>
              </div>
            </div>

            <VerificationTraceStrip
              steps={call.steps}
              selectedStage={selectedStage}
              onSelectStage={setSelectedStage}
            />

            <p
              className="mt-3 px-3.5 py-2.5 rounded-[12px] bg-[var(--mira-shell)] border border-[var(--mira-border)] text-[13px] text-[var(--mira-text)]"
              data-testid="plain-stage-note"
            >
              <span className="font-medium text-[var(--mira-accent)]">{activeStep.stage}</span>
              <span className="mx-1.5 text-[var(--mira-text-muted)]" aria-hidden="true">·</span>
              <span>{plainStepNote}</span>
            </p>
          </div>
        </section>

        {/* Bilingual Transcript */}
        <section
          className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5"
          aria-label="Bilingual transcript"
        >
          <div className="flex items-center justify-between gap-2 mb-4">
            <div>
              <h3 className="text-[15px] font-medium text-[var(--mira-text)]">
                Bilingual transcript
              </h3>
              <p className="text-[12px] text-[var(--mira-text-muted)]">
                Urdu rendered RTL in Noto Nastaliq Urdu · English rendered LTR
              </p>
            </div>
            <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
              {call.transcript.length} turns
            </span>
          </div>

          <div className="space-y-3">
            {call.transcript.length === 0 && (
              <p className="rounded-[12px] border border-dashed border-[var(--mira-border)] p-4 text-[13px] text-[var(--mira-text-muted)]">
                No final transcript turns have been persisted for this call yet.
              </p>
            )}
            {call.transcript.map((turn) => {
              const isUrdu = turn.language === 'ur';
              const isMira = turn.speaker === 'mira';
              const isActiveTurn =
                hasDemoAudio &&
                currentSec >= turn.timestampSec &&
                currentSec < turn.timestampSec + 25;

              return (
                <div
                  key={turn.id}
                  onClick={hasDemoAudio ? () => setCurrentSec(turn.timestampSec) : undefined}
                  className={`rounded-[14px] border border-l-[3px] p-4 transition-colors ${
                    hasDemoAudio ? 'cursor-pointer' : ''
                  } ${
                    isActiveTurn
                      ? 'border-[var(--mira-accent)] border-l-[var(--mira-accent)] bg-[var(--mira-accent-tint)]/35'
                      : isMira
                        ? 'border-[var(--mira-border)] border-l-[var(--mira-accent)] bg-[var(--mira-shell)]'
                        : 'border-[var(--mira-border)] border-l-[var(--mira-border-strong)] bg-[var(--mira-surface)] hover:bg-[var(--mira-shell)]/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-[12px] text-[var(--mira-text-muted)] mb-1.5">
                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${
                          isMira
                            ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)]'
                            : 'bg-[var(--mira-surface-muted)] text-[var(--mira-text)]'
                        }`}
                      >
                        {isMira ? (
                          <ShieldCheck className="w-3 h-3" strokeWidth={1.75} />
                        ) : (
                          <User className="w-3 h-3" strokeWidth={1.75} />
                        )}
                        <span>{isMira ? 'MIRA Agent' : 'Caller'}</span>
                      </span>
                      <span>· {isUrdu ? 'Urdu (RTL)' : 'English (LTR)'}</span>
                      {turn.stageTag && (
                        <span className="px-1.5 py-0.5 rounded-[5px] bg-[var(--mira-surface-muted)] text-[11px] text-[var(--mira-text)] font-medium">
                          {turn.stageTag}
                        </span>
                      )}
                    </div>
                    <span className="tabular-nums">{turn.timeLabel}</span>
                  </div>

                  <p
                    className={
                      isUrdu
                        ? 'font-urdu text-[16px] text-[var(--mira-text)] text-right leading-[2.2]'
                        : 'text-[14px] text-[var(--mira-text)] leading-relaxed text-left'
                    }
                    dir={isUrdu ? 'rtl' : 'ltr'}
                  >
                    {turn.text}
                  </p>

                  {turn.translationEn && (
                    <p className="mt-2 pt-2 border-t border-[var(--mira-border)] text-[12px] text-[var(--mira-text-muted)] leading-relaxed">
                      Translation: {turn.translationEn}
                    </p>
                  )}

                  {turn.verificationNote && (
                    <div className="mt-2 inline-flex items-center gap-1.5 text-[12px] font-medium text-[var(--mira-accent)]">
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
                      <span>{turn.verificationNote}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
