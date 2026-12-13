import test from 'node:test';
import assert from 'node:assert/strict';
import {
  computeLiveOverviewMetrics,
  computeAnalyticsSummary,
  computeDoctorDeskMetrics,
  computeLatencySeries,
  computeOutcomeFunnel,
  getKpiVisualMeta,
} from './analyticsLogic';
import { CALL_RECORDS } from '../data/miraData';
import { CLINIC_TIME_SLOTS } from '../data/calendarData';

test('getKpiVisualMeta returns 8-point sparkline series and semantic color per KPI', () => {
  const callsMeta = getKpiVisualMeta('calls-handled', '7d');
  const bookingsMeta = getKpiVisualMeta('bookings-confirmed', '30d');
  const falseMeta = getKpiVisualMeta('false-confirmations', '1d');

  assert.equal(callsMeta.trendPoints.length, 8);
  assert.equal(bookingsMeta.trendPoints.length, 8);
  assert.equal(falseMeta.trendPoints.length, 8);
  assert.notEqual(callsMeta.color, bookingsMeta.color);
  assert.equal(falseMeta.color, '#DC626B');
});

test('computeAnalyticsSummary aggregates verification latency, languages, intents, and hourly slots', () => {
  const summary = computeAnalyticsSummary(CALL_RECORDS, CLINIC_TIME_SLOTS);
  assert.ok(summary.avgVerifyMs !== null && summary.avgVerifyMs > 0);
  assert.ok(
    summary.medianDurationSec !== null && summary.medianDurationSec > 0
  );
  assert.equal(summary.durationSampleCount, CALL_RECORDS.length);
  assert.equal(
    summary.urduCount +
      summary.englishCount +
      summary.bilingualCount +
      summary.unknownLanguageCount,
    CALL_RECORDS.length
  );
  assert.equal(
    summary.confirmedCount +
      summary.recoveredCount +
      summary.failedCount +
      summary.pendingCount +
      summary.unknownCount +
      summary.cancelledCount,
    CALL_RECORDS.length
  );
  assert.ok(summary.intentCategories.length > 0);
  assert.equal(summary.languageBreakdown.length, 4);
  assert.equal(summary.hourlyLoad.length, 9);
});

test('duration and slot analytics exclude unavailable or unverified records', () => {
  const timed = { ...CALL_RECORDS[0], durationSec: 120 };
  const untimed = { ...CALL_RECORDS[1], durationSec: null };
  const durationSummary = computeAnalyticsSummary([timed, untimed], []);
  assert.equal(durationSummary.durationSampleCount, 1);
  assert.equal(durationSummary.medianDurationSec, 120);

  const slot = CLINIC_TIME_SLOTS.find((item) => item.status === 'open')!;
  const tenAmSlot = { ...slot, startHour: 10 };
  const slotSummary = computeAnalyticsSummary(
    [],
    [
      { ...tenAmSlot, status: 'verified' },
      { ...tenAmSlot, status: 'recovered' },
      { ...tenAmSlot, status: 'open' },
      { ...tenAmSlot, status: 'unknown' },
      { ...tenAmSlot, status: 'failed' },
    ]
  );
  const tenAm = slotSummary.hourlyLoad.find((item) => item.hourLabel === '10 AM');
  assert.deepEqual(tenAm, {
    hourLabel: '10 AM',
    booked: 2,
    open: 1,
    unresolved: 1,
    failed: 1,
  });

  const unclassified = computeAnalyticsSummary(
    [{ ...CALL_RECORDS[0], intent: 'Intent not captured' }],
    []
  );
  assert.equal(unclassified.intentCategories[0].label, 'Intent not recorded');
  const genericAppointment = computeAnalyticsSummary(
    [{ ...CALL_RECORDS[0], intent: 'Clinic appointment' }],
    []
  );
  assert.equal(genericAppointment.intentCategories[0].label, 'Intent not recorded');
});

test('computeDoctorDeskMetrics, computeOutcomeFunnel, and computeLatencySeries cover all calls accurately', () => {
  const allDocs = computeDoctorDeskMetrics(CALL_RECORDS, CLINIC_TIME_SLOTS, 'all');
  const totalDocCalls = allDocs.reduce((sum, d) => sum + d.calls, 0);
  assert.equal(totalDocCalls, CALL_RECORDS.length);

  const urduDocs = computeDoctorDeskMetrics(CALL_RECORDS, CLINIC_TIME_SLOTS, 'Urdu');
  const totalUrduCalls = urduDocs.reduce((sum, d) => sum + d.calls, 0);
  assert.equal(
    totalUrduCalls,
    CALL_RECORDS.filter((c) => c.language === 'Urdu').length
  );

  const funnel = computeOutcomeFunnel(CALL_RECORDS);
  assert.equal(funnel.length, 6);
  assert.equal(
    funnel.reduce((sum, f) => sum + f.count, 0),
    CALL_RECORDS.length
  );
  assert.ok(funnel.every((f) => f.count === 0 || f.sampleCallId !== undefined));

  const latency = computeLatencySeries(CALL_RECORDS);
  assert.equal(latency.length, 10);
  assert.ok(latency.every((p) => p.verifyMs > 0));
});

test('unresolved live calls remain separate from failures and verified outcomes', () => {
  const call = CALL_RECORDS[0];
  const unresolved = {
    ...call,
    source: 'live' as const,
    language: 'Unknown' as const,
    durationSec: null,
    verifiedStatus: 'unknown' as const,
    verifiedLabel: 'Outcome unknown' as const,
    postCondition: {
      ...call.postCondition,
      queryId: null,
      initialCheck: {
        ...call.postCondition.initialCheck,
        status: 'UNKNOWN' as const,
        passed: null,
      },
    },
  };

  const summary = computeAnalyticsSummary([unresolved], []);
  assert.equal(summary.unknownCount, 1);
  assert.equal(summary.pendingCount, 0);
  assert.equal(summary.failedCount, 0);
  assert.equal(summary.firstPassRatePct, null);
  assert.equal(summary.avgVerifyMs, null);
  assert.equal(summary.medianDurationSec, null);
  assert.equal(summary.durationSampleCount, 0);
  assert.equal(summary.unknownLanguageCount, 1);

  const doctor = computeDoctorDeskMetrics([unresolved], [], 'all')[0];
  assert.equal(doctor.unresolved, 1);
  assert.equal(doctor.callback, 0);
  assert.equal(doctor.verifyRatePct, null);

  const unknownBucket = computeOutcomeFunnel([unresolved]).find(
    (item) => item.id === 'unknown'
  );
  assert.equal(unknownBucket?.count, 1);

  const verified = {
    ...call,
    source: 'live' as const,
  };
  const liveMetrics = computeLiveOverviewMetrics([verified, unresolved], {
    startIso: call.calendarDateIso,
    endIso: call.calendarDateIso,
  });
  assert.equal(liveMetrics.kpis[0].value, '2');
  assert.equal(liveMetrics.kpis[1].value, '1');
  assert.equal(liveMetrics.kpis[2].value, '50.0%');
  assert.equal(liveMetrics.kpis[4].value, '1');
  assert.equal(liveMetrics.dailyVolume[0].totalCalls, 2);
  assert.equal(liveMetrics.languageStats.unknownPct, 50);
});
