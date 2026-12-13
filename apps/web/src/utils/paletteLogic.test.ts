import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DASHBOARD_PALETTES,
  DEFAULT_PALETTE_SELECTION,
  getReadableTextOnHex,
  normalizeHexColor,
  resolvePaletteCssVars,
} from './paletteLogic';

test('DASHBOARD_PALETTES includes 6 distinct themes with teal default', () => {
  assert.equal(DASHBOARD_PALETTES.length, 6);
  assert.equal(DASHBOARD_PALETTES[0].id, 'teal');
  assert.equal(DASHBOARD_PALETTES[0].tokens.accent, '#0F5F5A');
  const midnight = DASHBOARD_PALETTES.find((p) => p.id === 'midnight');
  assert.equal(midnight?.isDark, true);
});

test('getReadableTextOnHex picks white on dark accents and dark ink on bright accents', () => {
  assert.equal(getReadableTextOnHex('#0F5F5A'), '#FFFFFF');
  assert.equal(getReadableTextOnHex('#1E40AF'), '#FFFFFF');
  assert.equal(getReadableTextOnHex('#2DD4BF'), '#101418');
  assert.equal(getReadableTextOnHex('#FACC15'), '#101418');
});

test('resolvePaletteCssVars supports custom accent override and ignores malformed hex', () => {
  const baseVars = resolvePaletteCssVars(DEFAULT_PALETTE_SELECTION);
  assert.equal(baseVars['--mira-accent'], '#0F5F5A');
  assert.equal(baseVars['--mira-accent-fg'], '#FFFFFF');

  const customVars = resolvePaletteCssVars({
    presetId: 'cobalt',
    customAccentHex: '#7c3aed',
  });
  assert.equal(customVars['--mira-accent'], '#7C3AED');
  assert.equal(customVars['--mira-accent-rgb'], '124, 58, 237');
  assert.equal(customVars['--mira-canvas'], '#E6ECF4');

  const invalidVars = resolvePaletteCssVars({
    presetId: 'cobalt',
    customAccentHex: 'not-a-color',
  });
  assert.equal(invalidVars['--mira-accent'], '#1E40AF');
  assert.equal(normalizeHexColor('#abc'), '#AABBCC');
});
