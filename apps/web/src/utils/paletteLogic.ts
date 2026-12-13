export type DashboardPaletteId =
  | 'teal'
  | 'cobalt'
  | 'emerald'
  | 'sandstone'
  | 'plum'
  | 'midnight';

export interface DashboardPaletteTokens {
  canvas: string;
  shell: string;
  surface: string;
  surfaceMuted: string;
  surfaceHover: string;
  border: string;
  borderSubtle: string;
  borderStrong: string;
  text: string;
  textMuted: string;
  accent: string;
  accentHover: string;
  accentTint: string;
  accentBorder: string;
  accentSoftBorder: string;
  warning: string;
  warningFill: string;
  warningTint: string;
  warningBorder: string;
  danger: string;
  dangerFill: string;
  dangerTint: string;
  dangerBorder: string;
  hatchStroke: string;
  gaugeHatchStroke: string;
}

export interface DashboardPalettePreset {
  id: DashboardPaletteId;
  name: string;
  subtitle: string;
  isDark: boolean;
  tokens: DashboardPaletteTokens;
}

export interface PaletteSelection {
  presetId: DashboardPaletteId;
  customAccentHex: string | null;
}

export const DEFAULT_PALETTE_SELECTION: PaletteSelection = {
  presetId: 'teal',
  customAccentHex: null,
};

export const QUICK_ACCENT_SWATCHES = [
  { label: 'Deep Teal', hex: '#0F5F5A' },
  { label: 'Royal Cobalt', hex: '#1E40AF' },
  { label: 'Forest Green', hex: '#166534' },
  { label: 'Deep Violet', hex: '#5B21B6' },
  { label: 'Burnt Sienna', hex: '#9A3412' },
  { label: 'Ocean Cyan', hex: '#0E7490' },
  { label: 'Rose Crimson', hex: '#9F1239' },
  { label: 'Bright Mint', hex: '#2DD4BF' },
];

export const DASHBOARD_PALETTES: DashboardPalettePreset[] = [
  {
    id: 'teal',
    name: 'Clinical Teal',
    subtitle: 'Original neutral & teal',
    isDark: false,
    tokens: {
      canvas: '#E9ECEE',
      shell: '#F6F7F8',
      surface: '#FFFFFF',
      surfaceMuted: '#F3F5F6',
      surfaceHover: '#EAECEF',
      border: '#E4E7EA',
      borderSubtle: '#D8DCE1',
      borderStrong: '#C6CCD3',
      text: '#101418',
      textMuted: '#6B7480',
      accent: '#0F5F5A',
      accentHover: '#0B4A46',
      accentTint: '#E3F1EF',
      accentBorder: '#B9DCD7',
      accentSoftBorder: '#D7E4E2',
      warning: '#8E5B12',
      warningFill: '#B7791F',
      warningTint: '#FBF1DC',
      warningBorder: '#E4C282',
      danger: '#9E2A2A',
      dangerFill: '#C23B3B',
      dangerTint: '#FBE7E7',
      dangerBorder: '#EAB6B6',
      hatchStroke: '#9AA3AE',
      gaugeHatchStroke: '#B4BCC6',
    },
  },
  {
    id: 'cobalt',
    name: 'Royal Cobalt',
    subtitle: 'Ice slate & sapphire',
    isDark: false,
    tokens: {
      canvas: '#E6ECF4',
      shell: '#F5F8FC',
      surface: '#FFFFFF',
      surfaceMuted: '#EEF2F8',
      surfaceHover: '#E5EBF3',
      border: '#DDE4EE',
      borderSubtle: '#CFD8E6',
      borderStrong: '#BAC5D5',
      text: '#0F172A',
      textMuted: '#57647A',
      accent: '#1E40AF',
      accentHover: '#17328A',
      accentTint: '#E8EEFC',
      accentBorder: '#B9C9F5',
      accentSoftBorder: '#D2DDF7',
      warning: '#92580A',
      warningFill: '#B4690E',
      warningTint: '#FEF3D6',
      warningBorder: '#E4BF75',
      danger: '#B42318',
      dangerFill: '#D92D20',
      dangerTint: '#FEE4E2',
      dangerBorder: '#F3B4AE',
      hatchStroke: '#8C9AB0',
      gaugeHatchStroke: '#9CA9BC',
    },
  },
  {
    id: 'emerald',
    name: 'Forest Sage',
    subtitle: 'Mineral gray & emerald',
    isDark: false,
    tokens: {
      canvas: '#E7EFEA',
      shell: '#F5F8F6',
      surface: '#FFFFFF',
      surfaceMuted: '#EDF3EF',
      surfaceHover: '#E3EBE6',
      border: '#DCE5DF',
      borderSubtle: '#CCD8D0',
      borderStrong: '#B7C7BD',
      text: '#101C16',
      textMuted: '#5A6B62',
      accent: '#166534',
      accentHover: '#14532D',
      accentTint: '#E6F4EA',
      accentBorder: '#B4DFC1',
      accentSoftBorder: '#CFE9D7',
      warning: '#8E5B12',
      warningFill: '#B7791F',
      warningTint: '#FBF1DC',
      warningBorder: '#E4C282',
      danger: '#9E2A2A',
      dangerFill: '#C23B3B',
      dangerTint: '#FBE7E7',
      dangerBorder: '#EAB6B6',
      hatchStroke: '#8FA296',
      gaugeHatchStroke: '#A7B8AD',
    },
  },
  {
    id: 'sandstone',
    name: 'Warm Sandstone',
    subtitle: 'Limestone & terracotta',
    isDark: false,
    tokens: {
      canvas: '#EFEBE4',
      shell: '#F8F6F1',
      surface: '#FFFFFF',
      surfaceMuted: '#F2EFE8',
      surfaceHover: '#E9E4DB',
      border: '#E5DFD5',
      borderSubtle: '#D6CFC3',
      borderStrong: '#C4BBA9',
      text: '#1C1917',
      textMuted: '#6B635B',
      accent: '#9A3412',
      accentHover: '#7C2D12',
      accentTint: '#FBECE5',
      accentBorder: '#F1C4B2',
      accentSoftBorder: '#F5D9CD',
      warning: '#8E5B12',
      warningFill: '#B7791F',
      warningTint: '#FBF1DC',
      warningBorder: '#E4C282',
      danger: '#9E2A2A',
      dangerFill: '#C23B3B',
      dangerTint: '#FBE7E7',
      dangerBorder: '#EAB6B6',
      hatchStroke: '#A0968B',
      gaugeHatchStroke: '#B8AEA3',
    },
  },
  {
    id: 'plum',
    name: 'Deep Plum',
    subtitle: 'Cool lavender & violet',
    isDark: false,
    tokens: {
      canvas: '#ECEAF1',
      shell: '#F7F6FA',
      surface: '#FFFFFF',
      surfaceMuted: '#F0EEF6',
      surfaceHover: '#E6E3EF',
      border: '#E2DFEB',
      borderSubtle: '#D3CFE0',
      borderStrong: '#BEB8CF',
      text: '#181424',
      textMuted: '#625D75',
      accent: '#5B21B6',
      accentHover: '#4C1D95',
      accentTint: '#EFE9FD',
      accentBorder: '#CBB9F8',
      accentSoftBorder: '#DDD2FA',
      warning: '#8E5B12',
      warningFill: '#B7791F',
      warningTint: '#FBF1DC',
      warningBorder: '#E4C282',
      danger: '#9E2A2A',
      dangerFill: '#C23B3B',
      dangerTint: '#FBE7E7',
      dangerBorder: '#EAB6B6',
      hatchStroke: '#9791A8',
      gaugeHatchStroke: '#AEA8BF',
    },
  },
  {
    id: 'midnight',
    name: 'Midnight Slate',
    subtitle: 'Dark mode & bright teal',
    isDark: true,
    tokens: {
      canvas: '#0B111A',
      shell: '#111A27',
      surface: '#172233',
      surfaceMuted: '#1E2C40',
      surfaceHover: '#26364E',
      border: '#263449',
      borderSubtle: '#32435C',
      borderStrong: '#435877',
      text: '#F1F5F9',
      textMuted: '#94A3B8',
      accent: '#2DD4BF',
      accentHover: '#5EEAD4',
      accentTint: '#14353A',
      accentBorder: '#1F5C61',
      accentSoftBorder: '#1A484D',
      warning: '#FBBF24',
      warningFill: '#F59E0B',
      warningTint: '#36270B',
      warningBorder: '#6B4D12',
      danger: '#F87171',
      dangerFill: '#EF4444',
      dangerTint: '#3B161B',
      dangerBorder: '#74252C',
      hatchStroke: '#64748B',
      gaugeHatchStroke: '#475569',
    },
  },
];

export function normalizeHexColor(input: string): string | null {
  const cleaned = input.trim().replace(/^#/, '');
  if (/^[0-9a-fA-F]{6}$/.test(cleaned)) {
    return `#${cleaned.toUpperCase()}`;
  }
  if (/^[0-9a-fA-F]{3}$/.test(cleaned)) {
    const expanded = cleaned
      .split('')
      .map((c) => `${c}${c}`)
      .join('');
    return `#${expanded.toUpperCase()}`;
  }
  return null;
}

export function hexToRgbTuple(hex: string): [number, number, number] {
  const norm = normalizeHexColor(hex) ?? '#0F5F5A';
  const r = parseInt(norm.slice(1, 3), 16);
  const g = parseInt(norm.slice(3, 5), 16);
  const b = parseInt(norm.slice(5, 7), 16);
  return [r, g, b];
}

export function hexToRgbString(hex: string): string {
  const [r, g, b] = hexToRgbTuple(hex);
  return `${r}, ${g}, ${b}`;
}

export function mixHexColors(hexA: string, hexB: string, weightA: number): string {
  const [r1, g1, b1] = hexToRgbTuple(hexA);
  const [r2, g2, b2] = hexToRgbTuple(hexB);
  const w = Math.max(0, Math.min(1, weightA));
  const r = Math.round(r1 * w + r2 * (1 - w));
  const g = Math.round(g1 * w + g2 * (1 - w));
  const b = Math.round(b1 * w + b2 * (1 - w));
  return `#${[r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('').toUpperCase()}`;
}

export function getReadableTextOnHex(bgHex: string): '#FFFFFF' | '#101418' {
  const [r, g, b] = hexToRgbTuple(bgHex).map((channel) => {
    const c = channel / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  });
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return luminance > 0.38 ? '#101418' : '#FFFFFF';
}

export function getPalettePreset(id: DashboardPaletteId): DashboardPalettePreset {
  return DASHBOARD_PALETTES.find((p) => p.id === id) ?? DASHBOARD_PALETTES[0];
}

export function resolvePaletteCssVars(
  selection: PaletteSelection
): Record<string, string> {
  const preset = getPalettePreset(selection.presetId);
  const t = { ...preset.tokens };
  const customHex = selection.customAccentHex
    ? normalizeHexColor(selection.customAccentHex)
    : null;

  if (customHex) {
    t.accent = customHex;
    t.accentHover = mixHexColors(
      customHex,
      preset.isDark ? '#FFFFFF' : '#000000',
      preset.isDark ? 0.82 : 0.84
    );
    t.accentTint = mixHexColors(
      customHex,
      t.surface,
      preset.isDark ? 0.22 : 0.13
    );
    t.accentBorder = mixHexColors(customHex, t.border, 0.36);
    t.accentSoftBorder = mixHexColors(customHex, t.border, 0.2);
  }

  const accentFg = getReadableTextOnHex(t.accent);

  return {
    '--mira-canvas': t.canvas,
    '--mira-shell': t.shell,
    '--mira-surface': t.surface,
    '--mira-surface-muted': t.surfaceMuted,
    '--mira-surface-hover': t.surfaceHover,
    '--mira-border': t.border,
    '--mira-border-subtle': t.borderSubtle,
    '--mira-border-strong': t.borderStrong,
    '--mira-text': t.text,
    '--mira-text-muted': t.textMuted,
    '--mira-text-rgb': hexToRgbString(t.text),
    '--mira-text-muted-rgb': hexToRgbString(t.textMuted),
    '--mira-surface-rgb': hexToRgbString(t.surface),
    '--mira-accent': t.accent,
    '--mira-accent-hover': t.accentHover,
    '--mira-accent-tint': t.accentTint,
    '--mira-accent-tint-rgb': hexToRgbString(t.accentTint),
    '--mira-accent-border': t.accentBorder,
    '--mira-accent-soft-border': t.accentSoftBorder,
    '--mira-accent-fg': accentFg,
    '--mira-accent-rgb': hexToRgbString(t.accent),
    '--mira-warning': t.warning,
    '--mira-warning-fill': t.warningFill,
    '--mira-warning-tint': t.warningTint,
    '--mira-warning-border': t.warningBorder,
    '--mira-warning-rgb': hexToRgbString(t.warningFill),
    '--mira-danger': t.danger,
    '--mira-danger-fill': t.dangerFill,
    '--mira-danger-tint': t.dangerTint,
    '--mira-danger-border': t.dangerBorder,
    '--mira-danger-rgb': hexToRgbString(t.dangerFill),
    '--mira-hatch-stroke': t.hatchStroke,
    '--mira-gauge-hatch-stroke': t.gaugeHatchStroke,
    '--mira-shadow-sm': preset.isDark
      ? '0 1px 4px rgba(0, 0, 0, 0.4)'
      : '0 1px 3px rgba(16, 20, 24, 0.04)',
    '--mira-shadow-card': preset.isDark
      ? '0 1px 3px rgba(0, 0, 0, 0.36), 0 6px 18px rgba(0, 0, 0, 0.22)'
      : '0 1px 2px rgba(16, 20, 24, 0.03), 0 4px 14px rgba(16, 20, 24, 0.02)',
    '--mira-shadow-card-hover': preset.isDark
      ? '0 4px 12px rgba(0, 0, 0, 0.45), 0 10px 26px rgba(0, 0, 0, 0.3)'
      : '0 2px 6px rgba(16, 20, 24, 0.05), 0 10px 24px rgba(16, 20, 24, 0.04)',
    '--mira-shadow-popover': preset.isDark
      ? '0 14px 36px rgba(0, 0, 0, 0.56)'
      : '0 12px 32px rgba(16, 20, 24, 0.12)',
  };
}
