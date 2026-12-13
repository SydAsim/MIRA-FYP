import test from 'node:test';
import assert from 'node:assert/strict';
import {
  applySlotEdit,
  buildMonthMatrix,
  computeDailyEvaluationSeries,
  formatHour24,
  getWeekDateIsos,
  releaseBookedSlot,
  resolveDoctorSelectValue,
} from './calendarLogic';
import {
  CLINIC_DOCTORS,
  CLINIC_TIME_SLOTS,
  SEEDED_DAILY_EVAL_METRICS,
} from '../data/calendarData';

test('buildMonthMatrix generates accurate 42-cell 2026 November calendar', () => {
  const nov2026 = buildMonthMatrix(2026, 10); // November = 10
  assert.equal(nov2026.length, 42);
  // Nov 1, 2026 is Sunday -> index 0 should be 2026-11-01
  assert.equal(nov2026[0].dateIso, '2026-11-01');
  assert.equal(nov2026[0].inCurrentMonth, true);
  // Nov 28, 2026 is Saturday -> index 27
  assert.equal(nov2026[27].dateIso, '2026-11-28');
});

test('getWeekDateIsos returns 7 Sunday-to-Saturday dates containing anchor', () => {
  const week = getWeekDateIsos('2026-11-28');
  assert.equal(week.length, 7);
  assert.equal(week[0], '2026-11-22');
  assert.equal(week[6], '2026-11-28');
});

test('formatHour24 formats half-hour clinic slot boundaries', () => {
  assert.equal(formatHour24(8), '8:00 AM');
  assert.equal(formatHour24(11.5), '11:30 AM');
  assert.equal(formatHour24(14), '2:00 PM');
});

test('computeDailyEvaluationSeries incorporates newly booked verified slots', () => {
  const week = getWeekDateIsos('2026-11-28');
  const before = computeDailyEvaluationSeries(week, CLINIC_TIME_SLOTS, SEEDED_DAILY_EVAL_METRICS);
  const nov28Before = before.find((d) => d.dateIso === '2026-11-28')!;

  const withCustom = [
    ...CLINIC_TIME_SLOTS,
    {
      id: 'CUSTOM-1',
      dateIso: '2026-11-28',
      startHour: 15,
      startTimeLabel: '3:00 PM',
      durationMin: 30,
      doctor: 'Dr. Tariq Mehmood',
      patientName: 'Test Patient',
      intent: 'Cardiology consult',
      status: 'verified' as const,
    },
  ];
  const after = computeDailyEvaluationSeries(week, withCustom, SEEDED_DAILY_EVAL_METRICS);
  const nov28After = after.find((d) => d.dateIso === '2026-11-28')!;
  assert.equal(nov28After.verifiedBookings, nov28Before.verifiedBookings + 1);
});

test('resolveDoctorSelectValue maps short clinic names and preserves external doctors', () => {
  assert.equal(
    resolveDoctorSelectValue('Dr. Tariq Mehmood', CLINIC_DOCTORS),
    'Dr. Tariq Mehmood (Cardiology)'
  );
  assert.equal(
    resolveDoctorSelectValue('Dr. Fahad Qureshi', CLINIC_DOCTORS),
    'Dr. Fahad Qureshi'
  );
});

test('applySlotEdit updates booked slot fields, detects Urdu, and clears overlapping open slot', () => {
  // SLOT-261128-14 is on 2026-11-28 at 14:00 (failed); SLOT-261128-12 is open at 12:00
  const edited = applySlotEdit(CLINIC_TIME_SLOTS, 'SLOT-261128-14', {
    dateIso: '2026-11-28',
    startHour: 12,
    durationMin: 30,
    doctor: 'Dr. Nadia Raza (Dermatology)',
    patientName: 'عائشہ صدیقی',
    intent: 'Rescheduled lab review',
    status: 'verified',
  });

  const updatedSlot = edited.find((s) => s.id === 'SLOT-261128-14');
  assert.ok(updatedSlot);
  assert.equal(updatedSlot.startHour, 12);
  assert.equal(updatedSlot.startTimeLabel, '12:00 PM');
  assert.equal(updatedSlot.durationMin, 30);
  assert.equal(updatedSlot.doctor, 'Dr. Nadia Raza');
  assert.equal(updatedSlot.patientName, 'عائشہ صدیقی');
  assert.equal(updatedSlot.patientNameIsUrdu, true);
  assert.equal(updatedSlot.status, 'verified');
  assert.equal(updatedSlot.callId, 'CALL-8491');
  // Overlapping open placeholder at 12:00 on 2026-11-28 should be removed
  assert.equal(edited.some((s) => s.id === 'SLOT-261128-12'), false);
});

test('releaseBookedSlot reverts a booked slot back to an open reception slot', () => {
  const released = releaseBookedSlot(CLINIC_TIME_SLOTS, 'SLOT-261128-09');
  const slot = released.find((s) => s.id === 'SLOT-261128-09');
  assert.ok(slot);
  assert.equal(slot.status, 'open');
  assert.equal(slot.patientName, 'Open reception slot');
  assert.equal(slot.patientNameIsUrdu, false);
  assert.equal(slot.callId, undefined);
});
