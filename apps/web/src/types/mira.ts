export type MiraTab =
  | 'overview'
  | 'recent-calls'
  | 'calendar'
  | 'call-detail'
  | 'live-calls'
  | 'analytics';

export type CalendarViewMode = 'day' | 'week' | 'month' | 'year';

export type DateRangeKey = '7d' | '30d';

export type DatePresetKey = '1d' | '7d' | '30d' | 'custom';

export interface DateRangeSelection {
  preset: DatePresetKey;
  startIso: string;
  endIso: string;
  compareEnabled: boolean;
}

export type StateStage =
  | 'Plan'
  | 'Observe'
  | 'Execute'
  | 'Verify'
  | 'Recover'
  | 'Complete';

export type StepVisualState =
  | 'verified'
  | 'pending'
  | 'recovered'
  | 'failed'
  | 'skipped';

export type VerificationOutcome =
  | 'verified'
  | 'recovered'
  | 'failed'
  | 'pending'
  | 'unknown';
export type CallSource = 'demo' | 'live';

export type CallLanguage = 'Urdu' | 'English' | 'Bilingual' | 'Unknown';

export interface TraceStepDetail {
  stage: StateStage;
  status: StepVisualState;
  durationMs: number;
  timestamp: string;
  summary: string;
  clinicNote?: string;
  payload: string;
}

export interface TranscriptTurn {
  id: string;
  speaker: 'caller' | 'mira';
  language: 'ur' | 'en';
  text: string;
  translationEn?: string;
  timestampSec: number;
  timeLabel: string;
  stageTag?: StateStage;
  verificationNote?: string;
}

export interface PostConditionQuery {
  queryId: string | null;
  database: string;
  sql: string;
  executedAt: string;
  latencyMs: number;
  initialCheck: {
    status?: 'SATISFIED' | 'VIOLATED' | 'UNKNOWN';
    passed: boolean | null;
    rowsMatched: number;
    reason: string;
    rowPreview: Record<string, string | number | null>;
  };
  recoveredCheck?: {
    passed: boolean;
    rowsMatched: number;
    reason: string;
    rowPreview: Record<string, string | number | null>;
  };
}

export interface CallRecord {
  id: string;
  source?: CallSource;
  callerName: string;
  callerNameIsUrdu: boolean;
  phoneNumber: string;
  language: CallLanguage;
  intent: string;
  clinicDoctor: string;
  finalState: StateStage;
  verifiedStatus: VerificationOutcome;
  verifiedLabel:
    | 'Booking verified'
    | 'Recovered & verified'
    | 'Verification failed'
    | 'False confirmation'
    | 'Call in progress'
    | 'Outcome unknown';
  durationSec: number | null;
  durationLabel: string;
  timeLabel: string;
  callDayLabel: string;
  callDateLabel: string;
  calendarDateIso: string;
  sortTimestamp: number;
  slotAssigned?: string;
  outcomeSummary: string;
  steps: TraceStepDetail[];
  transcript: TranscriptTurn[];
  postCondition: PostConditionQuery;
}

export interface KpiMetric {
  id: string;
  label: string;
  value: string;
  delta: string;
  deltaDirection: 'up' | 'down';
  deltaTone: 'positive' | 'warning' | 'negative' | 'neutral';
  comparisonLabel: string;
}

export interface DailyCallVolume {
  day: string;
  totalCalls: number;
  verifiedBookings: number;
  pendingOrFailed: number;
  isPeak?: boolean;
  isWeekend?: boolean;
}

export interface LiveSession {
  id: string;
  source?: CallSource;
  callerName: string;
  callerNameIsUrdu: boolean;
  phoneNumber: string;
  language: CallLanguage;
  intent: string;
  currentStage: StateStage;
  elapsedSec: number;
  audioLevels: number[];
  lastUtterance: string;
  lastUtteranceIsUrdu: boolean;
  steps: TraceStepDetail[];
}

export interface EvaluationRun {
  runId: string;
  runLabel: string;
  callsPerSystem: number;
  miraFalseRate: number;
  baselineFalseRate: number;
  miraRecoveries: number;
  baselineFalseCount: number;
  miraFalseCount: number;
  medianLatencyDeltaMs: number;
}

export type TimeSlotStatus =
  | 'verified'
  | 'recovered'
  | 'failed'
  | 'unknown'
  | 'open';

export interface ClinicTimeSlot {
  id: string;
  dateIso: string;
  startHour: number;
  startTimeLabel: string;
  durationMin: number;
  doctor: string;
  patientName: string;
  patientNameIsUrdu?: boolean;
  intent: string;
  status: TimeSlotStatus;
  callId?: string;
}

export interface DailyEvalBarMetric {
  dateIso: string;
  dayLabel: string;
  callsCount: number;
  verifiedBookings: number;
  recoveries: number;
  miraFalseRate: number;
  baselineFalseRate: number;
}

