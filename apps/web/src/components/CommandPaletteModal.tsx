import { useEffect, useState } from 'react';
import { Search, ArrowRight, X } from 'lucide-react';
import type { CallRecord, MiraTab } from '../types/mira';

interface CommandPaletteModalProps {
  isOpen: boolean;
  onClose: () => void;
  calls: CallRecord[];
  onNavigateTab: (tab: MiraTab) => void;
  onSelectCall: (callId: string) => void;
}

export function CommandPaletteModal({
  isOpen,
  onClose,
  calls,
  onNavigateTab,
  onSelectCall,
}: CommandPaletteModalProps) {
  const [query, setQuery] = useState('');

  useEffect(() => {
    if (!isOpen) setQuery('');
  }, [isOpen]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const q = query.trim().toLowerCase();
  const matchedCalls = calls.filter((c) => {
    if (!q) return true;
    return (
      c.id.toLowerCase().includes(q) ||
      c.callerName.toLowerCase().includes(q) ||
      c.phoneNumber.toLowerCase().includes(q) ||
      c.intent.toLowerCase().includes(q) ||
      c.verifiedLabel.toLowerCase().includes(q)
    );
  });

  const navActions: Array<{ label: string; hint: string; tab: MiraTab }> = [
    { label: 'Overview', hint: 'KPIs, Verification Trace & Daily Volume', tab: 'overview' },
    { label: 'All calls', hint: 'Today, weekly & monthly log of patient calls & outcomes', tab: 'recent-calls' },
    { label: 'Calendar', hint: 'Clinic schedule & hourly timing slots', tab: 'calendar' },
    { label: 'Call detail', hint: 'Patient directory, audio, summary & transcript', tab: 'call-detail' },
    { label: 'Live calls', hint: 'Active voice sessions', tab: 'live-calls' },
    { label: 'Analytics', hint: 'Call trends, hourly slot load & doctor metrics', tab: 'analytics' },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-[var(--mira-text)]/25 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Quick search and navigation"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[540px] rounded-[20px] border border-[var(--mira-border)] bg-[var(--mira-surface)] shadow-xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3.5 border-b border-[var(--mira-border)]">
          <Search className="w-4 h-4 text-[var(--mira-text-muted)] shrink-0" strokeWidth={1.5} />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search calls, Urdu names, intents, or screens..."
            className="w-full text-[14px] text-[var(--mira-text)] placeholder-[var(--mira-text-muted)] bg-transparent focus:outline-none"
            aria-label="Search calls or screens"
          />
          <button
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-full hover:bg-[var(--mira-surface-muted)] flex items-center justify-center text-[var(--mira-text-muted)]"
            aria-label="Close search dialog"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        <div className="max-h-[360px] overflow-y-auto p-2 space-y-3">
          <div>
            <div className="px-2.5 py-1 text-[12px] font-medium text-[var(--mira-text-muted)]">
              Screens
            </div>
            <div className="space-y-0.5">
              {navActions.map((nav) => (
                <button
                  key={nav.tab}
                  type="button"
                  onClick={() => {
                    onNavigateTab(nav.tab);
                    onClose();
                  }}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-[12px] text-left hover:bg-[var(--mira-surface-muted)] transition-colors"
                >
                  <div>
                    <div className="text-[13px] font-medium text-[var(--mira-text)]">{nav.label}</div>
                    <div className="text-[12px] text-[var(--mira-text-muted)]">{nav.hint}</div>
                  </div>
                  <ArrowRight className="w-3.5 h-3.5 text-[var(--mira-text-muted)]" strokeWidth={1.5} />
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="px-2.5 py-1 text-[12px] font-medium text-[var(--mira-text-muted)]">
              Calls ({matchedCalls.length})
            </div>
            {matchedCalls.length === 0 ? (
              <div className="px-3 py-4 text-[13px] text-[var(--mira-text-muted)]">
                No calls match "{query}".
              </div>
            ) : (
              <div className="space-y-0.5">
                {matchedCalls.slice(0, 6).map((call) => (
                  <button
                    key={call.id}
                    type="button"
                    onClick={() => {
                      onSelectCall(call.id);
                      onClose();
                    }}
                    className="w-full flex items-center justify-between gap-3 px-3 py-2 rounded-[12px] text-left hover:bg-[var(--mira-surface-muted)] transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-code text-[12px] text-[var(--mira-text)] font-medium">
                          {call.id}
                        </span>
                        <span
                          className={`text-[13px] text-[var(--mira-text)] truncate ${
                            call.callerNameIsUrdu ? 'font-urdu leading-normal' : ''
                          }`}
                        >
                          {call.callerName}
                        </span>
                      </div>
                      <div className="text-[12px] text-[var(--mira-text-muted)] truncate">
                        {call.intent} · {call.verifiedLabel}
                      </div>
                    </div>
                    <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums shrink-0">
                      {call.timeLabel}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
