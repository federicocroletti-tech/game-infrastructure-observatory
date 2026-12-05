import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';

import { POLLING_POLICY } from './polling-policy';
import { polledResource } from './polled-resource';

describe('polledResource', () => {
  afterEach(() => {
    TestBed.resetTestingModule();
    vi.useRealTimers();
  });

  it('starts in loading state and treats an empty result as a successful response', async () => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [
        {
          provide: POLLING_POLICY,
          useValue: { intervalMs: 60_000, backoffBaseMs: 1_000, backoffMaxMs: 10_000 },
        },
      ],
    });

    const resource = TestBed.runInInjectionContext(() => polledResource(() => of<string[]>([])));
    expect(resource.loading()).toBe(true);
    TestBed.flushEffects();
    await vi.advanceTimersByTimeAsync(0);

    expect(resource.data()).toEqual([]);
    expect(resource.loading()).toBe(false);
    expect(resource.error()).toBeNull();
  });

  it('clears loading and exposes an API failure when the request fails', async () => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [
        {
          provide: POLLING_POLICY,
          useValue: { intervalMs: 60_000, backoffBaseMs: 1_000, backoffMaxMs: 10_000 },
        },
      ],
    });

    const resource = TestBed.runInInjectionContext(() =>
      polledResource(() => throwError(() => new Error('offline'))),
    );
    TestBed.flushEffects();
    await vi.advanceTimersByTimeAsync(0);

    expect(resource.loading()).toBe(false);
    expect(resource.data()).toBeUndefined();
    expect(resource.error()?.kind).toBe('unexpected');
  });
});
