import { Check, AlertTriangle, RotateCcw, Clock, Minus } from 'lucide-react';
import type { StateStage, TraceStepDetail } from '../types/mira';

interface VerificationTraceStripProps {
  steps: TraceStepDetail[];
  compact?: boolean;
  selectedStage?: StateStage | null;
  onSelectStage?: (stage: StateStage) => void;
}

export function VerificationTraceStrip({
  steps,
  compact = false,
  selectedStage = null,
  onSelectStage,
}: VerificationTraceStripProps) {
  return (
    <div
      className="grid grid-cols-3 sm:grid-cols-6 gap-2"
      role="list"
      aria-label="State machine verification trace"
    >
      {steps.map((step) => {
        const isSelected = selectedStage === step.stage;
        const isInteractive = Boolean(onSelectStage);

        let surfaceClass = 'bg-[var(--mira-surface-muted)] text-[var(--mira-text-muted)] border-[var(--mira-border)]';
        let IconComp = Minus;

        if (step.status === 'verified') {
          surfaceClass = 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] border-[var(--mira-accent)]';
          IconComp = Check;
        } else if (step.status === 'pending') {
          surfaceClass = 'hatch-pending text-[var(--mira-text)] border-[var(--mira-border-subtle)]';
          IconComp = Clock;
        } else if (step.status === 'recovered') {
          surfaceClass = 'bg-[var(--mira-warning-tint)] text-[var(--mira-warning)] border-[var(--mira-warning-border)]';
          IconComp = RotateCcw;
        } else if (step.status === 'failed') {
          surfaceClass = 'bg-[var(--mira-danger-tint)] text-[var(--mira-danger)] border-[var(--mira-danger-border)]';
          IconComp = AlertTriangle;
        } else if (step.status === 'skipped') {
          surfaceClass = 'bg-[var(--mira-shell)] text-[var(--mira-text-muted)] border-dashed border-[var(--mira-border-subtle)]';
          IconComp = Minus;
        }

        const inner = (
          <>
            <div className="flex items-center justify-between gap-1 w-full">
              <span
                className={`${
                  compact ? 'text-[11px]' : 'text-[12px]'
                } font-medium leading-none whitespace-nowrap`}
              >
                {step.stage}
              </span>
              <IconComp
                className={compact ? 'w-3 h-3 shrink-0' : 'w-3.5 h-3.5 shrink-0'}
                strokeWidth={1.75}
                aria-hidden="true"
              />
            </div>
            {!compact && (
              <div className="mt-1.5 flex items-center justify-between gap-1 text-[11px] opacity-85 tabular-nums">
                <span className="truncate capitalize">
                  {step.status === 'skipped' ? 'Not needed' : step.status}
                </span>
                {step.durationMs > 0 && <span>{step.durationMs}ms</span>}
              </div>
            )}
          </>
        );

        const baseClasses = `rounded-[10px] border text-left transition-all duration-150 ${
          compact ? 'px-2.5 py-2' : 'px-3 py-2.5'
        } ${surfaceClass} ${
          isSelected ? 'ring-2 ring-[var(--mira-text)] ring-offset-1 ring-offset-[var(--mira-surface)]' : ''
        }`;

        if (isInteractive) {
          return (
            <button
              key={step.stage}
              type="button"
              onClick={() => onSelectStage?.(step.stage)}
              className={`${baseClasses} cursor-pointer hover:opacity-95 hover:-translate-y-[1px]`}
              aria-pressed={isSelected}
            >
              {inner}
            </button>
          );
        }

        return (
          <div key={step.stage} role="listitem" className={baseClasses}>
            {inner}
          </div>
        );
      })}
    </div>
  );
}
