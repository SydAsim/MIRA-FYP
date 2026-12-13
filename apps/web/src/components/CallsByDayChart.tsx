import {
  BarChart,
  Bar,
  XAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { MoreHorizontal } from 'lucide-react';
import type { DailyCallVolume } from '../types/mira';

interface CallsByDayChartProps {
  data: DailyCallVolume[];
  onInspectDay?: (day: string) => void;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: DailyCallVolume }>;
}

function CallsTooltip({ active, payload }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const item = payload[0].payload;
  return (
    <div className="rounded-[12px] border border-[var(--mira-border)] bg-[var(--mira-surface)] px-3 py-2.5 shadow-sm text-[12px]">
      <div className="font-medium text-[var(--mira-text)] mb-1">{item.day}</div>
      <div className="flex items-center justify-between gap-4 text-[var(--mira-text-muted)] tabular-nums">
        <span>Total calls</span>
        <span className="font-medium text-[var(--mira-text)]">{item.totalCalls}</span>
      </div>
      <div className="flex items-center justify-between gap-4 text-[var(--mira-accent)] tabular-nums">
        <span>Verified bookings</span>
        <span className="font-medium">{item.verifiedBookings}</span>
      </div>
      <div className="flex items-center justify-between gap-4 text-[var(--mira-text-muted)] tabular-nums">
        <span>Inquiries / unbooked</span>
        <span className="font-medium text-[var(--mira-text)]">{item.pendingOrFailed}</span>
      </div>
    </div>
  );
}

export function CallsByDayChart({ data, onInspectDay }: CallsByDayChartProps) {
  const peakDay = data.find((d) => d.isPeak) ?? data[0];

  return (
    <section
      className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] shadow-[var(--mira-shadow-card)] p-5 flex flex-col justify-between"
      aria-label="Calls by day"
    >
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <h2 className="text-[15px] font-medium text-[var(--mira-text)]">Calls by day</h2>
          <p className="text-[12px] text-[var(--mira-text-muted)] mt-0.5 tabular-nums">
            Peak {peakDay?.day}: {peakDay?.totalCalls} calls · {peakDay?.verifiedBookings} verified
          </p>
        </div>
        <button
          type="button"
          onClick={() => onInspectDay?.(peakDay?.day ?? 'Thu')}
          className="w-8 h-8 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-hover)] hover:border-[var(--mira-border-strong)] flex items-center justify-center text-[var(--mira-text-muted)] transition-colors shrink-0"
          aria-label="Filter calls by peak day"
          title="Filter calls by peak day"
        >
          <MoreHorizontal className="w-4 h-4" strokeWidth={1.5} />
        </button>
      </div>

      <div className="h-[176px] w-full" data-testid="calls-by-day-chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 4, left: 4, bottom: 0 }} barCategoryGap="24%">
            <defs>
              <pattern
                id="miraHatchMuted"
                width="7"
                height="7"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <rect width="7" height="7" fill="var(--mira-surface-muted)" />
                <line x1="0" y1="0" x2="0" y2="7" stroke="var(--mira-hatch-stroke)" strokeWidth="2.4" />
              </pattern>
              <pattern
                id="miraHatchSoftTeal"
                width="7"
                height="7"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <rect width="7" height="7" fill="var(--mira-accent-tint)" />
                <line x1="0" y1="0" x2="0" y2="7" stroke="var(--mira-accent)" strokeOpacity="0.45" strokeWidth="2.4" />
              </pattern>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--mira-border)" strokeDasharray="3 3" />
            <XAxis
              dataKey="day"
              axisLine={false}
              tickLine={false}
              tick={{ fill: 'var(--mira-text-muted)', fontSize: 12 }}
              dy={4}
            />
            <Tooltip content={<CallsTooltip />} cursor={{ fill: 'rgba(var(--mira-accent-rgb), 0.06)' }} />
            <Bar
              dataKey="totalCalls"
              radius={[14, 14, 14, 14]}
              isAnimationActive={false}
              onClick={(entry) => {
                const payload = (entry as unknown as { payload?: DailyCallVolume })?.payload;
                if (payload?.day && onInspectDay) onInspectDay(payload.day);
              }}
              className="cursor-pointer"
            >
              {data.map((entry) => {
                let fill = 'url(#miraHatchSoftTeal)';
                let stroke = 'var(--mira-accent-border)';
                if (entry.isPeak) {
                  fill = 'var(--mira-accent)';
                  stroke = 'var(--mira-accent)';
                } else if (entry.isWeekend) {
                  fill = 'url(#miraHatchMuted)';
                  stroke = 'var(--mira-border-subtle)';
                }
                return <Cell key={entry.day} fill={fill} stroke={stroke} strokeWidth={1} />;
              })}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-3 pt-3 border-t border-[var(--mira-border)] flex items-center justify-between text-[12px] text-[var(--mira-text-muted)]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] bg-[var(--mira-accent)]" aria-hidden="true" />
            <span>Peak verified</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] hatch-accent border border-[var(--mira-accent-border)]" aria-hidden="true" />
            <span>Weekday</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-[3px] hatch-pending border border-[var(--mira-border-subtle)]" aria-hidden="true" />
            <span>Weekend</span>
          </span>
        </div>
      </div>
    </section>
  );
}
