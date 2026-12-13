import { useEffect, useRef, useState } from 'react';
import {
  Calendar,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import type { DatePresetKey, DateRangeSelection } from '../types/mira';
import { TODAY_ISO } from '../data/calendarData';
import {
  diffDaysInclusive,
  formatDateRangeLabel,
  getPresetRange,
  getPreviousPeriodRange,
  shiftDateRange,
} from '../utils/dateRangeLogic';

interface DateRangePickerProps {
  value: DateRangeSelection;
  onChange: (next: DateRangeSelection) => void;
}

const PRESET_OPTIONS: Array<{
  id: Exclude<DatePresetKey, 'custom'>;
  shortLabel: string;
  title: string;
}> = [
  { id: '1d', shortLabel: 'Today', title: 'Today' },
  { id: '7d', shortLabel: '7D', title: 'Last 7 days' },
  { id: '30d', shortLabel: '30D', title: 'Last 30 days' },
];

export function DateRangePicker({ value, onChange }: DateRangePickerProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [draftStart, setDraftStart] = useState(value.startIso);
  const [draftEnd, setDraftEnd] = useState(value.endIso);
  const [validationError, setValidationError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setDraftStart(value.startIso);
    setDraftEnd(value.endIso);
    setValidationError(null);
  }, [value.startIso, value.endIso]);

  useEffect(() => {
    if (!isOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setIsOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  const activeLabel = formatDateRangeLabel(value.startIso, value.endIso);
  const prevWindow = getPreviousPeriodRange(value.startIso, value.endIso);
  const prevLabel = formatDateRangeLabel(prevWindow.startIso, prevWindow.endIso);
  const dayCount = diffDaysInclusive(value.startIso, value.endIso);
  const canStepForward = value.endIso < TODAY_ISO;

  const selectPreset = (preset: Exclude<DatePresetKey, 'custom'>) => {
    const nextBounds = getPresetRange(preset, TODAY_ISO);
    onChange({
      ...value,
      preset,
      startIso: nextBounds.startIso,
      endIso: nextBounds.endIso,
    });
    setIsOpen(false);
  };

  const handleShift = (direction: -1 | 1) => {
    const shifted = shiftDateRange(
      value.startIso,
      value.endIso,
      direction,
      TODAY_ISO
    );
    const default7 = getPresetRange('7d', TODAY_ISO);
    const default30 = getPresetRange('30d', TODAY_ISO);
    const default1 = getPresetRange('1d', TODAY_ISO);

    let matchedPreset: DatePresetKey = 'custom';
    if (
      shifted.startIso === default1.startIso &&
      shifted.endIso === default1.endIso
    ) {
      matchedPreset = '1d';
    } else if (
      shifted.startIso === default7.startIso &&
      shifted.endIso === default7.endIso
    ) {
      matchedPreset = '7d';
    } else if (
      shifted.startIso === default30.startIso &&
      shifted.endIso === default30.endIso
    ) {
      matchedPreset = '30d';
    }

    onChange({
      ...value,
      preset: matchedPreset,
      startIso: shifted.startIso,
      endIso: shifted.endIso,
    });
  };

  const handleApplyCustom = () => {
    if (!draftStart || !draftEnd) {
      setValidationError('Select both start and end dates.');
      return;
    }
    if (draftStart > draftEnd) {
      setValidationError('Start date must be on or before end date.');
      return;
    }
    setValidationError(null);
    onChange({
      ...value,
      preset: 'custom',
      startIso: draftStart,
      endIso: draftEnd > TODAY_ISO ? TODAY_ISO : draftEnd,
    });
    setIsOpen(false);
  };

  return (
    <div
      ref={containerRef}
      className="relative flex flex-wrap items-center gap-2"
      data-testid="date-range-picker"
    >
      {/* 1-click quick preset selector */}
      <div
        className="inline-flex items-center h-9 p-1 rounded-full bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
        role="group"
        aria-label="Quick reporting presets"
      >
        {PRESET_OPTIONS.map((opt) => {
          const isActive = value.preset === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => selectPreset(opt.id)}
              aria-pressed={isActive}
              className={`h-7 px-2.5 rounded-full text-[12px] font-medium transition-colors whitespace-nowrap ${
                isActive
                  ? 'bg-[var(--mira-surface)] text-[var(--mira-accent)] shadow-xs'
                  : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
              }`}
            >
              {opt.shortLabel}
            </button>
          );
        })}
      </div>

      {/* Interactive step arrows + custom date range popover trigger */}
      <div className="inline-flex items-center h-9 rounded-full bg-[var(--mira-surface)] border border-[var(--mira-border)] p-0.5">
        <button
          type="button"
          onClick={() => handleShift(-1)}
          aria-label="Previous period"
          title="Previous period"
          className="w-7 h-7 rounded-full flex items-center justify-center text-[var(--mira-text-muted)] hover:bg-[var(--mira-surface-muted)] hover:text-[var(--mira-text)] transition-colors"
        >
          <ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.75} />
        </button>

        <button
          type="button"
          onClick={() => setIsOpen((prev) => !prev)}
          aria-expanded={isOpen}
          aria-haspopup="dialog"
          aria-label={`Select reporting date range (${activeLabel})`}
          className="inline-flex items-center gap-1.5 h-7 px-2.5 rounded-full hover:bg-[var(--mira-surface-muted)] text-[12px] font-medium text-[var(--mira-text)] transition-colors whitespace-nowrap"
        >
          <Calendar className="w-3.5 h-3.5 text-[var(--mira-accent)] shrink-0" strokeWidth={1.75} />
          <span className="tabular-nums">{activeLabel}</span>
          {value.compareEnabled && (
            <span className="hidden xl:inline text-[11px] font-normal text-[var(--mira-text-muted)]">
              · vs {prevLabel}
            </span>
          )}
          <ChevronDown
            className={`w-3.5 h-3.5 text-[var(--mira-text-muted)] transition-transform ${
              isOpen ? 'rotate-180' : ''
            }`}
            strokeWidth={1.75}
          />
        </button>

        <button
          type="button"
          onClick={() => handleShift(1)}
          disabled={!canStepForward}
          aria-label="Next period"
          title={canStepForward ? 'Next period' : 'Already at latest date'}
          className="w-7 h-7 rounded-full flex items-center justify-center text-[var(--mira-text-muted)] hover:bg-[var(--mira-surface-muted)] hover:text-[var(--mira-text)] disabled:opacity-35 disabled:hover:bg-transparent transition-colors"
        >
          <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.75} />
        </button>
      </div>

      {/* Popover */}
      {isOpen && (
        <div
          role="dialog"
          aria-label="Reporting period options"
          className="absolute left-0 sm:left-auto sm:right-0 top-[calc(100%+8px)] z-40 w-[min(344px,calc(100vw-2rem))] rounded-[18px] bg-[var(--mira-surface)] border border-[var(--mira-border)] shadow-[var(--mira-shadow-popover)] p-4 space-y-3.5"
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="text-[13px] font-medium text-[var(--mira-text)]">
                Reporting period
              </div>
              <div className="text-[11px] text-[var(--mira-text-muted)] tabular-nums">
                {activeLabel} · {dayCount} {dayCount === 1 ? 'day' : 'days'}
              </div>
            </div>
            {value.preset === 'custom' && (
              <span className="px-2 py-0.5 rounded-full bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] text-[11px] font-medium">
                Custom
              </span>
            )}
          </div>

          {/* Preset list */}
          <div className="space-y-1">
            {PRESET_OPTIONS.map((opt) => {
              const bounds = getPresetRange(opt.id, TODAY_ISO);
              const boundsLabel = formatDateRangeLabel(
                bounds.startIso,
                bounds.endIso
              );
              const active = value.preset === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => selectPreset(opt.id)}
                  className={`w-full flex items-center justify-between gap-3 px-3 py-2 rounded-[10px] text-left text-[12px] transition-colors ${
                    active
                      ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] font-medium'
                      : 'hover:bg-[var(--mira-surface-muted)] text-[var(--mira-text)]'
                  }`}
                >
                  <span>{opt.title}</span>
                  <span className="inline-flex items-center gap-1.5 text-[11px] tabular-nums opacity-80">
                    <span>{boundsLabel}</span>
                    {active && <Check className="w-3.5 h-3.5" strokeWidth={2} />}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Custom range inputs */}
          <div className="pt-3 border-t border-[var(--mira-border)] space-y-2.5">
            <div className="text-[11px] font-medium uppercase tracking-[0.04em] text-[var(--mira-text-muted)]">
              Custom dates
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="block text-[11px] text-[var(--mira-text-muted)] mb-1">
                  From
                </span>
                <input
                  type="date"
                  value={draftStart}
                  max={TODAY_ISO}
                  onChange={(e) => {
                    setDraftStart(e.target.value);
                    setValidationError(null);
                  }}
                  aria-label="Custom start date"
                  className="w-full h-8 px-2 rounded-[8px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] text-[var(--mira-text)] focus:outline-none focus:border-[var(--mira-accent)]"
                />
              </label>
              <label className="block">
                <span className="block text-[11px] text-[var(--mira-text-muted)] mb-1">
                  To
                </span>
                <input
                  type="date"
                  value={draftEnd}
                  max={TODAY_ISO}
                  onChange={(e) => {
                    setDraftEnd(e.target.value);
                    setValidationError(null);
                  }}
                  aria-label="Custom end date"
                  className="w-full h-8 px-2 rounded-[8px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] text-[var(--mira-text)] focus:outline-none focus:border-[var(--mira-accent)]"
                />
              </label>
            </div>
            {validationError && (
              <p className="text-[11px] text-[var(--mira-danger)]" role="alert">
                {validationError}
              </p>
            )}
            <button
              type="button"
              onClick={handleApplyCustom}
              className="w-full h-8 rounded-[10px] bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[12px] font-medium transition-colors"
            >
              Apply custom range
            </button>
          </div>

          {/* Comparison toggle */}
          <div className="pt-3 border-t border-[var(--mira-border)] flex items-center justify-between gap-3">
            <div>
              <div className="text-[12px] font-medium text-[var(--mira-text)]">
                Compare to prior period
              </div>
              <div className="text-[11px] text-[var(--mira-text-muted)] tabular-nums">
                {value.compareEnabled ? `Showing vs ${prevLabel}` : 'Deltas hidden'}
              </div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={value.compareEnabled}
              aria-label="Compare to prior period"
              onClick={() =>
                onChange({ ...value, compareEnabled: !value.compareEnabled })
              }
              className={`relative w-10 h-6 rounded-full transition-colors shrink-0 ${
                value.compareEnabled ? 'bg-[var(--mira-accent)]' : 'bg-[var(--mira-border-subtle)]'
              }`}
            >
              <span
                className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-[var(--mira-surface)] shadow-xs transition-transform ${
                  value.compareEnabled ? 'translate-x-4' : 'translate-x-0'
                }`}
              />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
