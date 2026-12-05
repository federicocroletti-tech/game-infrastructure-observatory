import { firstValueFrom, of, take, throwError } from 'rxjs';

import { pollStream } from './poll-stream';

const policy = { intervalMs: 60_000, backoffBaseMs: 1_000, backoffMaxMs: 10_000 };

describe('pollStream', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('treats a successful empty response as data rather than a failure', async () => {
    vi.useFakeTimers();
    const result = firstValueFrom(pollStream(() => of<string[]>([]), policy).pipe(take(1)));
    await vi.advanceTimersByTimeAsync(0);
    await expect(result).resolves.toMatchObject({ kind: 'success', value: [] });
  });

  it('keeps polling after a failed request and exposes the failure', async () => {
    vi.useFakeTimers();
    const result = firstValueFrom(
      pollStream(
        () => throwError(() => new Error('offline')),
        policy,
        () => 0.5,
      ).pipe(take(1)),
    );
    await vi.advanceTimersByTimeAsync(0);
    await expect(result).resolves.toMatchObject({
      kind: 'failure',
      failure: { kind: 'unexpected' },
      consecutiveFailures: 1,
    });
  });
});
