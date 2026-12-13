import type { ClinicTimeSlot, DailyEvalBarMetric, TimeSlotStatus } from '../types/mira';

export interface CalendarCell {
  dateIso: string;
  dayNumber: number;
  inCurrentMonth: boolean;
}

export interface SlotEditInput {
  dateIso: string;
  startHour: number;
  durationMin: number;
  doctor: string;
  patientName: string;
  intent: string;
  status: Exclude<TimeSlotStatus, 'open'>;
}

export const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

export const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
export const WEEKDAY_INITIALS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

export function toIsoDate(year: number, monthIndex: number, day: number): string {
  const m = String(monthIndex + 1).padStart(2, '0');
  const d = String(day).padStart(2, '0');
  return `${year}-${m}-${d}`;
}

export function parseIsoDate(dateIso: string): { year: number; monthIndex: number; day: number } {
  const [y, m, d] = dateIso.split('-').map(Number);
  return { year: y, monthIndex: m - 1, day: d };
}

export function addDaysIso(dateIso: string, deltaDays: number): string {
  const { year, monthIndex, day } = parseIsoDate(dateIso);
  const dt = new Date(Date.UTC(year, monthIndex, day + deltaDays));
  return toIsoDate(dt.getUTCFullYear(), dt.getUTCMonth(), dt.getUTCDate());
}

export function buildMonthMatrix(year: number, monthIndex: number): CalendarCell[] {
  const firstDayOfWeek = new Date(Date.UTC(year, monthIndex, 1)).getUTCDay();
  const daysInMonth = new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
  const daysInPrevMonth = new Date(Date.UTC(year, monthIndex, 0)).getUTCDate();

  const cells: CalendarCell[] = [];

  // Leading days from previous month
  for (let i = firstDayOfWeek - 1; i >= 0; i--) {
    const prevDay = daysInPrevMonth - i;
    const prevDt = new Date(Date.UTC(year, monthIndex - 1, prevDay));
    cells.push({
      dateIso: toIsoDate(prevDt.getUTCFullYear(), prevDt.getUTCMonth(), prevDt.getUTCDate()),
      dayNumber: prevDay,
      inCurrentMonth: false,
    });
  }

  // Current month days
  for (let d = 1; d <= daysInMonth; d++) {
    cells.push({
      dateIso: toIsoDate(year, monthIndex, d),
      dayNumber: d,
      inCurrentMonth: true,
    });
  }

  // Trailing days to complete 42 cells (6 rows x 7 cols)
  let nextDay = 1;
  while (cells.length < 42) {
    const nextDt = new Date(Date.UTC(year, monthIndex + 1, nextDay));
    cells.push({
      dateIso: toIsoDate(nextDt.getUTCFullYear(), nextDt.getUTCMonth(), nextDt.getUTCDate()),
      dayNumber: nextDay,
      inCurrentMonth: false,
    });
    nextDay += 1;
  }

  return cells;
}

export function getWeekDateIsos(anchorIso: string): string[] {
  const { year, monthIndex, day } = parseIsoDate(anchorIso);
  const dt = new Date(Date.UTC(year, monthIndex, day));
  const dow = dt.getUTCDay(); // 0 = Sun
  const sundayIso = addDaysIso(anchorIso, -dow);
  return Array.from({ length: 7 }, (_, i) => addDaysIso(sundayIso, i));
}

export function formatHour24(hour24: number): string {
  const whole = Math.floor(hour24);
  const mins = Math.round((hour24 - whole) * 60);
  const suffix = whole >= 12 ? 'PM' : 'AM';
  const hour12 = whole % 12 === 0 ? 12 : whole % 12;
  return `${hour12}:${String(mins).padStart(2, '0')} ${suffix}`;
}

export function stripDoctorSpecialty(doctor: string): string {
  return doctor.replace(/\s*\(.*\)$/, '').trim();
}

export function resolveDoctorSelectValue(
  slotDoctor: string,
  doctorOptions: readonly string[]
): string {
  const normalized = stripDoctorSpecialty(slotDoctor);
  const match = doctorOptions.find(
    (opt) => opt === slotDoctor || stripDoctorSpecialty(opt) === normalized
  );
  return match ?? slotDoctor;
}

export function applySlotEdit(
  slots: ClinicTimeSlot[],
  slotId: string,
  edit: SlotEditInput
): ClinicTimeSlot[] {
  const trimmedPatient = edit.patientName.trim();
  const isUrdu = /[\u0600-\u06FF]/.test(trimmedPatient);
  const normalizedDoctor = stripDoctorSpecialty(edit.doctor);
  const targetHourFloor = Math.floor(edit.startHour);

  return slots
    .filter(
      (s) =>
        s.id === slotId ||
        !(
          s.status === 'open' &&
          s.dateIso === edit.dateIso &&
          Math.floor(s.startHour) === targetHourFloor
        )
    )
    .map((s) => {
      if (s.id !== slotId) return s;
      return {
        ...s,
        dateIso: edit.dateIso,
        startHour: edit.startHour,
        startTimeLabel: formatHour24(edit.startHour),
        durationMin: edit.durationMin,
        doctor: normalizedDoctor || s.doctor,
        patientName: trimmedPatient || s.patientName,
        patientNameIsUrdu: isUrdu,
        intent: edit.intent.trim() || 'Clinic consultation',
        status: edit.status,
      };
    });
}

export function releaseBookedSlot(
  slots: ClinicTimeSlot[],
  slotId: string
): ClinicTimeSlot[] {
  return slots.map((s) => {
    if (s.id !== slotId) return s;
    return {
      ...s,
      patientName: 'Open reception slot',
      patientNameIsUrdu: false,
      intent: 'Available for booking',
      status: 'open',
      callId: undefined,
    };
  });
}

export function computeDailyEvaluationSeries(
  weekDates: string[],
  slots: ClinicTimeSlot[],
  seededMetrics: Record<string, Omit<DailyEvalBarMetric, 'dateIso' | 'dayLabel'>>
): DailyEvalBarMetric[] {
  return weekDates.map((dateIso) => {
    const { monthIndex, day } = parseIsoDate(dateIso);
    const dt = new Date(Date.UTC(parseIsoDate(dateIso).year, monthIndex, day));
    const dayLabel = `${WEEKDAY_SHORT[dt.getUTCDay()]} ${day}`;
    const daySlots = slots.filter((s) => s.dateIso === dateIso);
    const extraVerified = daySlots.filter(
      (s) => s.status === 'verified' && s.id.startsWith('CUSTOM-')
    ).length;

    const seeded = seededMetrics[dateIso];
    if (seeded) {
      return {
        dateIso,
        dayLabel,
        ...seeded,
        verifiedBookings: seeded.verifiedBookings + extraVerified,
        callsCount: seeded.callsCount + extraVerified,
      };
    }

    const verifiedCount = daySlots.filter(
      (s) => s.status === 'verified' || s.status === 'recovered'
    ).length;
    const recoveredCount = daySlots.filter((s) => s.status === 'recovered').length;
    const failedCount = daySlots.filter((s) => s.status === 'failed').length;
    const totalCalls = Math.max(verifiedCount + failedCount + 6, 12);
    const miraFalseRate = failedCount > 0 ? Number(((failedCount / totalCalls) * 100).toFixed(1)) : 0;
    const baselineFalseRate = Number((8 + ((day * 3) % 9)).toFixed(1));

    return {
      dateIso,
      dayLabel,
      callsCount: totalCalls,
      verifiedBookings: verifiedCount + 14,
      recoveries: recoveredCount + 1,
      miraFalseRate,
      baselineFalseRate,
    };
  });
}
