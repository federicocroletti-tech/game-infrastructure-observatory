import { DICTIONARIES } from './dictionary';
import { translateWith } from './translation';

describe('translateWith', () => {
  it('uses the selected language and interpolates parameters', () => {
    expect(translateWith(DICTIONARIES, 'it', 'common.showing', { from: 1, to: 5, total: 8 })).toBe(
      '1–5 di 8',
    );
  });

  it('falls back to English and keeps a missing key visible', () => {
    expect(translateWith(DICTIONARIES, 'it', 'dashboard.title')).toBe(
      'Stato delle infrastrutture gaming',
    );
    expect(translateWith(DICTIONARIES, 'en', 'missing.translation')).toBe('missing.translation');
  });
});
