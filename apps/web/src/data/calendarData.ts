import type { ClinicTimeSlot, DailyEvalBarMetric } from '../types/mira';

const KARACHI_TIME_ZONE = 'Asia/Karachi';

function getKarachiDatePart(date: Date, type: 'year' | 'month' | 'day'): string {
  const part = new Intl.DateTimeFormat('en', {
    timeZone: KARACHI_TIME_ZONE,
    [type]: type === 'year' ? 'numeric' : '2-digit',
  })
    .formatToParts(date)
    .find((item) => item.type === type)?.value;
  return part ?? '';
}

export function getKarachiDateIso(date = new Date()): string {
  return `${getKarachiDatePart(date, 'year')}-${getKarachiDatePart(date, 'month')}-${getKarachiDatePart(date, 'day')}`;
}

export function getKarachiMinutesAfterMidnight(date = new Date()): number {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: KARACHI_TIME_ZONE,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date);
  const hour = Number(parts.find((item) => item.type === 'hour')?.value ?? 0);
  const minute = Number(parts.find((item) => item.type === 'minute')?.value ?? 0);
  return hour * 60 + minute;
}

export const TODAY_ISO = getKarachiDateIso();
export const TODAY_LABEL = new Intl.DateTimeFormat('en-US', {
  timeZone: 'UTC',
  weekday: 'short',
  month: 'short',
  day: 'numeric',
}).format(new Date(`${TODAY_ISO}T00:00:00Z`));

export const CLINIC_DOCTORS = [
  'Dr. Tariq Mehmood (Cardiology)',
  'Dr. Nadia Raza (Dermatology)',
  'Dr. Kamran Siddiq (Orthopedics)',
  'Dr. Sadia Anwar (Pediatrics)',
  'Dr. Mahnoor Ali (Physiotherapy)',
  'Pathology Desk',
];

export const CLINIC_TIME_SLOTS: ClinicTimeSlot[] = [
  // Week of Nov 22 - Nov 28, 2026 (Current week around Today Nov 28)
  {
    id: 'SLOT-261123-14',
    dateIso: '2026-11-23',
    startHour: 14,
    startTimeLabel: '2:00 PM',
    durationMin: 60,
    doctor: 'Dr. Nadia Raza',
    patientName: 'Bilal Ahmad',
    intent: 'Dermatology initial visit',
    status: 'verified',
    callId: 'CALL-8475',
  },
  {
    id: 'SLOT-261123-11',
    dateIso: '2026-11-23',
    startHour: 11,
    startTimeLabel: '11:00 AM',
    durationMin: 60,
    doctor: 'Dr. Tariq Mehmood',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  {
    id: 'SLOT-261124-10',
    dateIso: '2026-11-24',
    startHour: 10,
    startTimeLabel: '10:00 AM',
    durationMin: 60,
    doctor: 'Dr. Sadia Anwar',
    patientName: 'زینب فاطمہ',
    patientNameIsUrdu: true,
    intent: 'Pediatric vaccination',
    status: 'recovered',
    callId: 'CALL-8479',
  },
  {
    id: 'SLOT-261124-14',
    dateIso: '2026-11-24',
    startHour: 14,
    startTimeLabel: '2:00 PM',
    durationMin: 60,
    doctor: 'Dr. Kamran Siddiq',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  {
    id: 'SLOT-261125-09',
    dateIso: '2026-11-25',
    startHour: 11.75,
    startTimeLabel: '11:45 AM',
    durationMin: 45,
    doctor: 'Dr. Fahad Qureshi',
    patientName: 'عمر فاروق نیازی',
    patientNameIsUrdu: true,
    intent: 'Dental scaling audit',
    status: 'failed',
    callId: 'CALL-8483',
  },
  {
    id: 'SLOT-261125-16',
    dateIso: '2026-11-25',
    startHour: 16,
    startTimeLabel: '4:00 PM',
    durationMin: 60,
    doctor: 'Dr. Kamran Siddiq',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  {
    id: 'SLOT-261126-11',
    dateIso: '2026-11-26',
    startHour: 11,
    startTimeLabel: '11:00 AM',
    durationMin: 60,
    doctor: 'Dr. Nadia Raza',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  {
    id: 'SLOT-261126-15',
    dateIso: '2026-11-26',
    startHour: 15,
    startTimeLabel: '3:00 PM',
    durationMin: 60,
    doctor: 'Dr. Tariq Mehmood',
    patientName: 'Zara Sheikh',
    intent: 'Cancelled & slot released',
    status: 'open',
    callId: 'CALL-8486',
  },
  {
    id: 'SLOT-261127-16',
    dateIso: '2026-11-27',
    startHour: 16,
    startTimeLabel: '4:00 PM',
    durationMin: 60,
    doctor: 'Dr. Kamran Siddiq',
    patientName: 'حاجی محمد اسماعیل بٹ',
    patientNameIsUrdu: true,
    intent: 'Orthopedic consult',
    status: 'verified',
    callId: 'CALL-8489',
  },
  {
    id: 'SLOT-261127-13',
    dateIso: '2026-11-27',
    startHour: 13,
    startTimeLabel: '1:00 PM',
    durationMin: 60,
    doctor: 'Dr. Nadia Raza',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  // Today: Saturday Nov 28, 2026 (rich timing slots)
  {
    id: 'SLOT-261128-09',
    dateIso: '2026-11-28',
    startHour: 9,
    startTimeLabel: '9:00 AM',
    durationMin: 60,
    doctor: 'Dr. Tariq Mehmood',
    patientName: 'حاجی محمد اسماعیل بٹ',
    patientNameIsUrdu: true,
    intent: 'Cardiology ECG & review',
    status: 'verified',
    callId: 'CALL-8489',
  },
  {
    id: 'SLOT-261128-10',
    dateIso: '2026-11-28',
    startHour: 10,
    startTimeLabel: '10:00 AM',
    durationMin: 60,
    doctor: 'Dr. Sadia Anwar',
    patientName: 'زینب فاطمہ',
    patientNameIsUrdu: true,
    intent: 'Pediatric vaccination',
    status: 'verified',
    callId: 'CALL-8479',
  },
  {
    id: 'SLOT-261128-11',
    dateIso: '2026-11-28',
    startHour: 11.5,
    startTimeLabel: '11:30 AM',
    durationMin: 60,
    doctor: 'Dr. Tariq Mehmood',
    patientName: 'سید محمد عبد الرحمٰن قریشی',
    patientNameIsUrdu: true,
    intent: 'Slot #412 recovered & confirmed',
    status: 'recovered',
    callId: 'CALL-8492',
  },
  {
    id: 'SLOT-261128-12',
    dateIso: '2026-11-28',
    startHour: 12,
    startTimeLabel: '12:00 PM',
    durationMin: 60,
    doctor: 'Dr. Nadia Raza',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
  {
    id: 'SLOT-261128-14',
    dateIso: '2026-11-28',
    startHour: 14,
    startTimeLabel: '2:00 PM',
    durationMin: 60,
    doctor: 'Pathology Desk',
    patientName: 'Ayesha Siddiqui',
    intent: 'LIS timeout escalation hold',
    status: 'failed',
    callId: 'CALL-8491',
  },
  {
    id: 'SLOT-261128-15',
    dateIso: '2026-11-28',
    startHour: 15,
    startTimeLabel: '3:00 PM',
    durationMin: 60,
    doctor: 'Dr. Mahnoor Ali',
    patientName: 'Sanaullah Khan',
    intent: 'Physiotherapy session',
    status: 'verified',
    callId: 'CALL-8490',
  },
  {
    id: 'SLOT-261128-16',
    dateIso: '2026-11-28',
    startHour: 16,
    startTimeLabel: '4:00 PM',
    durationMin: 60,
    doctor: 'Dr. Kamran Siddiq',
    patientName: 'Open reception slot',
    intent: 'Available for booking',
    status: 'open',
  },
];

export const SEEDED_DAILY_EVAL_METRICS: Record<
  string,
  Omit<DailyEvalBarMetric, 'dateIso' | 'dayLabel'>
> = {
  '2026-11-22': {
    callsCount: 39,
    verifiedBookings: 23,
    recoveries: 2,
    miraFalseRate: 0.0,
    baselineFalseRate: 10.3,
  },
  '2026-11-23': {
    callsCount: 58,
    verifiedBookings: 41,
    recoveries: 4,
    miraFalseRate: 0.0,
    baselineFalseRate: 12.1,
  },
  '2026-11-24': {
    callsCount: 64,
    verifiedBookings: 46,
    recoveries: 6,
    miraFalseRate: 1.6,
    baselineFalseRate: 14.1,
  },
  '2026-11-25': {
    callsCount: 53,
    verifiedBookings: 38,
    recoveries: 3,
    miraFalseRate: 1.9,
    baselineFalseRate: 11.3,
  },
  '2026-11-26': {
    callsCount: 78,
    verifiedBookings: 56,
    recoveries: 8,
    miraFalseRate: 0.0,
    baselineFalseRate: 15.4,
  },
  '2026-11-27': {
    callsCount: 69,
    verifiedBookings: 49,
    recoveries: 5,
    miraFalseRate: 0.0,
    baselineFalseRate: 11.6,
  },
  '2026-11-28': {
    callsCount: 51,
    verifiedBookings: 34,
    recoveries: 3,
    miraFalseRate: 0.0,
    baselineFalseRate: 9.8,
  },
};
