import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Palette, RotateCcw } from 'lucide-react';
import {
  DASHBOARD_PALETTES,
  DEFAULT_PALETTE_SELECTION,
  QUICK_ACCENT_SWATCHES,
  getPalettePreset,
  normalizeHexColor,
  type PaletteSelection,
} from '../utils/paletteLogic';

interface ThemePalettePickerProps {
  value: PaletteSelection;
  onChange: (next: PaletteSelection) => void;
  compact?: boolean;
  defaultSelection?: PaletteSelection;
}

export function ThemePalettePicker({
  value,
  onChange,
  compact = false,
  defaultSelection = DEFAULT_PALETTE_SELECTION,
}: ThemePalettePickerProps) {
  const [isOpen, setIsOpen] = useState(false);
  const activePreset = getPalettePreset(value.presetId);
  const activeAccent =
    (value.customAccentHex && normalizeHexColor(value.customAccentHex)) ||
    activePreset.tokens.accent;
  const [hexDraft, setHexDraft] = useState(activeAccent);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setHexDraft(activeAccent);
  }, [activeAccent]);

  useEffect(() => {
    if (!isOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setIsOpen(false);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    window.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      window.removeEventListener('keydown', handleEscape);
    };
  }, [isOpen]);

  const isModified =
    value.presetId !== defaultSelection.presetId ||
    Boolean(value.customAccentHex);

  const handleApplyHexDraft = () => {
    const normalized = normalizeHexColor(hexDraft);
    if (normalized) {
      onChange({
        presetId: value.presetId,
        customAccentHex: normalized,
      });
    } else {
      setHexDraft(activeAccent);
    }
  };

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => setIsOpen((v) => !v)}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        aria-label={`Change dashboard color palette (${activePreset.name})`}
        className={
          compact
            ? 'w-9 h-9 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] flex items-center justify-center text-[var(--mira-text)] transition-colors'
            : 'inline-flex items-center gap-2 h-9 px-3 rounded-full bg-[var(--mira-surface)] border border-[var(--mira-border)] hover:border-[var(--mira-border-strong)] text-[12px] font-medium text-[var(--mira-text)] transition-colors whitespace-nowrap shrink-0'
        }
      >
        {compact ? (
          <Palette className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.75} />
        ) : (
          <>
            <span className="inline-flex items-center -space-x-1" aria-hidden="true">
              <span
                className="w-3 h-3 rounded-full border border-[var(--mira-border-strong)]"
                style={{ backgroundColor: activePreset.tokens.canvas }}
              />
              <span
                className="w-3 h-3 rounded-full border border-[var(--mira-border-strong)]"
                style={{ backgroundColor: activePreset.tokens.surface }}
              />
              <span
                className="w-3 h-3 rounded-full border border-white/60"
                style={{ backgroundColor: activeAccent }}
              />
            </span>
            <span>{activePreset.name}</span>
            {value.customAccentHex && (
              <span className="text-[11px] text-[var(--mira-text-muted)]">· Custom</span>
            )}
            <ChevronDown
              className={`w-3.5 h-3.5 text-[var(--mira-text-muted)] transition-transform ${
                isOpen ? 'rotate-180' : ''
              }`}
              strokeWidth={1.75}
            />
          </>
        )}
      </button>

      {isOpen && (
        <div
          role="dialog"
          aria-label="Dashboard color palette"
          className="absolute right-0 top-[calc(100%+8px)] z-50 w-[min(392px,calc(100vw-2rem))] rounded-[18px] bg-[var(--mira-surface)] border border-[var(--mira-border)] shadow-[var(--mira-shadow-popover)] p-4 space-y-4"
        >
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="text-[13px] font-medium text-[var(--mira-text)]">
                Color palette
              </div>
              <div className="text-[11px] text-[var(--mira-text-muted)]">
                Choose a theme preset or any custom accent color
              </div>
            </div>
            {isModified && (
              <button
                type="button"
                onClick={() => onChange(defaultSelection)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[var(--mira-surface-muted)] hover:bg-[var(--mira-surface-hover)] text-[11px] font-medium text-[var(--mira-text)] transition-colors whitespace-nowrap"
              >
                <RotateCcw className="w-3 h-3" strokeWidth={1.75} />
                <span>Reset</span>
              </button>
            )}
          </div>

          {/* Curated Full-Theme Presets */}
          <div className="grid grid-cols-2 gap-2">
            {DASHBOARD_PALETTES.map((preset) => {
              const selected =
                value.presetId === preset.id && !value.customAccentHex;
              const isBasePreset = value.presetId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  aria-pressed={isBasePreset}
                  onClick={() =>
                    onChange({
                      presetId: preset.id,
                      customAccentHex: null,
                    })
                  }
                  className={`flex items-start justify-between gap-2 p-2.5 rounded-[12px] border text-left transition-colors ${
                    isBasePreset
                      ? 'border-[var(--mira-accent)] bg-[var(--mira-accent-tint)]'
                      : 'border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-muted)]'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 mb-1.5">
                      <span
                        className="w-3.5 h-3.5 rounded-full border border-[var(--mira-border-strong)] shrink-0"
                        style={{ backgroundColor: preset.tokens.canvas }}
                      />
                      <span
                        className="w-3.5 h-3.5 rounded-full border border-[var(--mira-border-strong)] shrink-0"
                        style={{ backgroundColor: preset.tokens.surface }}
                      />
                      <span
                        className="w-3.5 h-3.5 rounded-full border border-[var(--mira-border-strong)] shrink-0"
                        style={{ backgroundColor: preset.tokens.accent }}
                      />
                    </div>
                    <div className="text-[12px] font-medium text-[var(--mira-text)] truncate">
                      {preset.name}
                    </div>
                    <div className="text-[10.5px] text-[var(--mira-text-muted)] leading-snug">
                      {preset.subtitle}
                    </div>
                  </div>
                  {selected && (
                    <Check
                      className="w-3.5 h-3.5 text-[var(--mira-accent)] shrink-0 mt-0.5"
                      strokeWidth={2}
                    />
                  )}
                </button>
              );
            })}
          </div>

          {/* Custom Accent Color Picker */}
          <div className="pt-3 border-t border-[var(--mira-border)] space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-medium uppercase tracking-[0.04em] text-[var(--mira-text-muted)]">
                Custom accent color
              </span>
              {value.customAccentHex && (
                <button
                  type="button"
                  onClick={() =>
                    onChange({
                      presetId: value.presetId,
                      customAccentHex: null,
                    })
                  }
                  className="text-[11px] font-medium text-[var(--mira-accent)] hover:underline"
                >
                  Use preset accent
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {QUICK_ACCENT_SWATCHES.map((swatch) => {
                const isSelected = activeAccent === swatch.hex.toUpperCase();
                return (
                  <button
                    key={swatch.hex}
                    type="button"
                    onClick={() =>
                      onChange({
                        presetId: value.presetId,
                        customAccentHex: swatch.hex,
                      })
                    }
                    title={swatch.label}
                    aria-label={`Choose ${swatch.label} accent (${swatch.hex})`}
                    className={`w-6 h-6 rounded-full transition-transform hover:scale-110 flex items-center justify-center ${
                      isSelected
                        ? 'ring-2 ring-[var(--mira-text)] ring-offset-2 ring-offset-[var(--mira-surface)]'
                        : 'border border-[var(--mira-border-strong)]'
                    }`}
                    style={{ backgroundColor: swatch.hex }}
                  />
                );
              })}
            </div>

            <div className="flex items-center gap-2 pt-1">
              <label className="relative flex items-center justify-center w-9 h-8 rounded-[10px] border border-[var(--mira-border)] overflow-hidden cursor-pointer shrink-0">
                <input
                  type="color"
                  value={activeAccent}
                  onChange={(e) =>
                    onChange({
                      presetId: value.presetId,
                      customAccentHex: e.target.value.toUpperCase(),
                    })
                  }
                  aria-label="Pick any custom accent color"
                  className="absolute inset-[-6px] w-[calc(100%+12px)] h-[calc(100%+12px)] cursor-pointer border-0 p-0"
                />
              </label>

              <input
                type="text"
                value={hexDraft}
                onChange={(e) => setHexDraft(e.target.value)}
                onBlur={handleApplyHexDraft}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    handleApplyHexDraft();
                  }
                }}
                placeholder="#0F5F5A"
                aria-label="Custom accent hex code"
                className="flex-1 h-8 px-2.5 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[12px] font-mono-code text-[var(--mira-text)] focus:outline-none focus:border-[var(--mira-accent)]"
              />

              <button
                type="button"
                onClick={handleApplyHexDraft}
                className="h-8 px-3 rounded-[10px] bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[12px] font-medium transition-colors whitespace-nowrap"
              >
                Apply
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
