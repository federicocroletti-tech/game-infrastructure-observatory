import { viewOfReading } from './status-presentation';

describe('viewOfReading', () => {
  it('never presents a missing or unavailable reading as operational', () => {
    expect(viewOfReading(null)).toMatchObject({
      status: 'unknown',
      freshness: 'unavailable',
      stale: false,
    });
    expect(
      viewOfReading({
        status: 'operational',
        freshness: 'unavailable',
        basis: 'none',
        checked_at: null,
        age_seconds: null,
      }),
    ).toMatchObject({ status: 'unknown', stale: false });
  });

  it('preserves the last known status while explicitly marking it stale', () => {
    expect(
      viewOfReading({
        status: 'operational',
        freshness: 'stale',
        basis: 'official',
        checked_at: '2026-11-22T00:00:00Z',
        age_seconds: 3600,
      }),
    ).toMatchObject({ status: 'operational', freshness: 'stale', stale: true, ageSeconds: 3600 });
  });
});
