import test from 'node:test';
import assert from 'node:assert/strict';
import {
  computeOverviewMetricsForRange,
  formatDateRangeLabel,
  getPresetRange,
  getPreviousPeriodRange,
  shiftDateRange,
} from './dateRangeLogic';

test('getPresetRange builds 1d, 7d, and 30d bounds anchored to 2026-11-28', () => {
  assert.deepEqual(getPresetRange('1d', '2026-11-28'), {
    startIso: '2026-11-28',
    endIso: '2026-11-28',
  });
  assert.deepEqual(getPresetRange('7d', '2026-11-28'), {
    startIso: '2026-11-22',
    endIso: '2026-11-28',
  });
  assert.deepEqual(getPresetRange('30d', '2026-11-28'), {
    startIso: '2026-10-30',
    endIso: '2026-11-28',
  });
});

test('shiftDateRange steps backward and clamps forward shifts at maxEndIso', () => {
  const prevWeek = shiftDateRange('2026-11-22', '2026-11-28', -1, '2026-11-28');
  assert.deepEqual(prevWeek, { startIso: '2026-11-15', endIso: '2026-11-21' });

  const clampedForward = shiftDateRange('2026-11-19', '2026-11-25', 1, '2026-11-28');
  assert.deepEqual(clampedForward, { startIso: '2026-11-22', endIso: '2026-11-28' });
});

test('getPreviousPeriodRange and formatDateRangeLabel handle single and multi-day spans', () => {
  const prev = getPreviousPeriodRange('2026-11-22', '2026-11-28');
  assert.deepEqual(prev, {
    startIso: '2026-11-15',
    endIso: '2026-11-21',
    dayCount: 7,
  });

  assert.equal(formatDateRangeLabel('2026-11-28', '2026-11-28'), 'Nov 28, 2026');
  assert.equal(formatDateRangeLabel('2026-11-22', '2026-11-28'), 'Nov 22 – Nov 28');
});

test('computeOverviewMetricsForRange returns exact 7d/30d benchmarks and honors compareEnabled', () => {
  const week = computeOverviewMetricsForRange({
    preset: '7d',
    startIso: '2026-11-22',
    endIso: '2026-11-28',
    compareEnabled: true,
  }, '2026-11-28');
  assert.equal(week.kpis[0].value, '412');
  assert.equal(week.kpis[0].comparisonLabel, 'vs Nov 15 – Nov 21');

  const todayNoCompare = computeOverviewMetricsForRange({
    preset: '1d',
    startIso: '2026-11-28',
    endIso: '2026-11-28',
    compareEnabled: false,
  }, '2026-11-28');
  assert.equal(todayNoCompare.dayCount, 1);
  assert.equal(todayNoCompare.dailyVolume.length, 1);
  assert.equal(todayNoCompare.kpis[0].comparisonLabel, 'Comparison off');
});
