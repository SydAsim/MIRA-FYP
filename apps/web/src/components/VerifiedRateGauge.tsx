import { MoreHorizontal } from 'lucide-react';

interface VerifiedRateGaugeProps {
  ratePct: number;
  confirmedCount: number;
  attemptCount: number;
  urduPct: number;
  englishPct: number;
  bilingualPct: number;
  unknownPct: number;
  onInspectAnalytics?: () => void;
}

export function VerifiedRateGauge({
  ratePct,
  confirmedCount,
  attemptCount,
  urduPct,
  englishPct,
  bilingualPct,
  unknownPct,
  onInspectAnalytics,
}: VerifiedRateGaugeProps) {
  // Semi-circle arc geometry
  const radius = 84;
  const cx = 110;
  const cy = 102;
  const circumference = Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, ratePct));
  const verifiedStrokeLen = (clamped / 100) * circumference;

  return (
    <section
      className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5 flex flex-col justify-between"
      aria-label="Verified-confirmation rate"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-medium text-[var(--mira-text)]">
          Verified-confirmation rate
        </h2>
        <button
          type="button"
          onClick={onInspectAnalytics}
          className="w-8 h-8 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-hover)] hover:border-[var(--mira-border-strong)] flex items-center justify-center text-[var(--mira-text-muted)] transition-colors shrink-0"
          aria-label="Open analytics breakdown"
          title="Open analytics breakdown"
        >
          <MoreHorizontal className="w-4 h-4" strokeWidth={1.5} />
        </button>
      </div>

      <div className="mt-2 flex flex-col items-center">
        <div className="relative w-[220px] h-[126px]">
          <svg
            viewBox="0 0 220 124"
            className="w-full h-full overflow-visible"
            role="img"
            aria-label={`Verified-confirmation rate ${ratePct}%`}
          >
            <defs>
              <pattern
                id="miraGaugeHatch"
                width="6"
                height="6"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <rect width="6" height="6" fill="var(--mira-surface-muted)" />
                <line x1="0" y1="0" x2="0" y2="6" stroke="var(--mira-gauge-hatch-stroke)" strokeWidth="2" />
              </pattern>
            </defs>

            {/* Subtle outer framing hairline arc */}
            <path
              d={`M ${cx - (radius + 14)} ${cy} A ${radius + 14} ${radius + 14} 0 0 1 ${cx + (radius + 14)} ${cy}`}
              fill="none"
              stroke="var(--mira-accent-soft-border)"
              strokeWidth="1.5"
              strokeDasharray="3 4"
            />

            {/* Background hatched remainder arc */}
            <path
              d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
              fill="none"
              stroke="url(#miraGaugeHatch)"
              strokeWidth="18"
              strokeLinecap="round"
            />

            {/* Verified solid accent arc */}
            <path
              d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
              fill="none"
              stroke="var(--mira-accent)"
              strokeWidth="18"
              strokeLinecap="round"
              strokeDasharray={`${verifiedStrokeLen} ${circumference}`}
            />
          </svg>

          <div className="absolute inset-x-0 bottom-1 flex flex-col items-center text-center">
            <span className="text-[32px] font-normal tracking-tight text-[var(--mira-text)] tabular-nums leading-none">
              {ratePct.toFixed(1)}%
            </span>
            <span className="text-[12px] text-[var(--mira-text-muted)] mt-1.5 tabular-nums">
              {confirmedCount} verified outcomes out of {attemptCount} calls
            </span>
          </div>
        </div>
      </div>

      {/* Language split */}
      <div className="mt-4 pt-3.5 border-t border-[var(--mira-border)]">
        <div className="flex items-center justify-between text-[12px] mb-2">
          <span className="text-[var(--mira-text-muted)]">Call languages</span>
          <span className="inline-flex flex-wrap items-center justify-end gap-x-2.5 gap-y-1 text-[var(--mira-text)] font-medium tabular-nums">
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-[var(--mira-accent)]" aria-hidden="true" />
              <span>Urdu {urduPct}%</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2 h-2 rounded-full hatch-pending border border-[var(--mira-border-strong)]" aria-hidden="true" />
              <span>English {englishPct}%</span>
            </span>
            {bilingualPct > 0 && (
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-[var(--mira-warning-fill)]" aria-hidden="true" />
                <span>Bilingual {bilingualPct}%</span>
              </span>
            )}
            {unknownPct > 0 && (
              <span className="inline-flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-slate-400" aria-hidden="true" />
                <span>Unknown {unknownPct}%</span>
              </span>
            )}
          </span>
        </div>
        <div className="h-2.5 w-full rounded-full overflow-hidden flex bg-[var(--mira-surface-muted)]">
          <div
            className="h-full bg-[var(--mira-accent)] transition-all duration-300"
            style={{ width: `${urduPct}%` }}
            title={`Urdu ${urduPct}%`}
          />
          <div
            className="h-full hatch-pending border border-[var(--mira-border-subtle)] transition-all duration-300"
            style={{ width: `${englishPct}%` }}
            title={`English ${englishPct}%`}
          />
          <div
            className="h-full bg-[var(--mira-warning-fill)] transition-all duration-300"
            style={{ width: `${bilingualPct}%` }}
            title={`Bilingual ${bilingualPct}%`}
          />
          <div
            className="h-full bg-slate-400 transition-all duration-300"
            style={{ width: `${unknownPct}%` }}
            title={`Unknown ${unknownPct}%`}
          />
        </div>
      </div>
    </section>
  );
}
