import {
  Observable,
  catchError,
  defaultIfEmpty,
  defer,
  expand,
  filter,
  map,
  of,
  switchMap,
  take,
  timer,
} from 'rxjs';

import { ApiFailure, classifyFailure } from '../api/api-failure';
import { DEFAULT_POLLING_POLICY, PollingPolicy, nextDelayMs } from './polling-policy';

export type PollEvent<T> =
  | { readonly kind: 'success'; readonly value: T; readonly at: Date; readonly nextAt: Date }
  | {
      readonly kind: 'failure';
      readonly failure: ApiFailure;
      readonly at: Date;
      readonly nextAt: Date;
      readonly consecutiveFailures: number;
    };

type Attempt<T> =
  { readonly ok: true; readonly value: T } | { readonly ok: false; readonly failure: ApiFailure };

interface Step<T> {
  readonly event: PollEvent<T> | null;
  readonly failures: number;
  readonly delayMs: number;
}

const NO_RESPONSE: ApiFailure = {
  kind: 'unexpected',
  status: null,
  code: null,
  requestId: null,
  retryAfterSeconds: null,
};

/**
 * One event per attempt. The first attempt runs at once, then each attempt waits the delay chosen
 * by the policy. Failures never end the stream, and unsubscribing cancels the pending timer.
 * `expand` keeps at most one timer alive, so long-running tabs do not accumulate subscriptions.
 */
export function pollStream<T>(
  load: () => Observable<T>,
  policy: PollingPolicy = DEFAULT_POLLING_POLICY,
  random?: () => number,
): Observable<PollEvent<T>> {
  const start: Step<T> = { event: null, failures: 0, delayMs: 0 };
  return of(start).pipe(
    expand((step) =>
      timer(step.delayMs).pipe(
        switchMap(() => attemptOnce(load)),
        map((attempt) => nextStep(step.failures, attempt, policy, random)),
      ),
    ),
    filter((step): step is Step<T> & { readonly event: PollEvent<T> } => step.event !== null),
    map((step) => step.event),
  );
}

function attemptOnce<T>(load: () => Observable<T>): Observable<Attempt<T>> {
  return defer(load).pipe(
    take(1),
    map((value): Attempt<T> => ({ ok: true, value })),
    defaultIfEmpty<Attempt<T>, Attempt<T>>({ ok: false, failure: NO_RESPONSE }),
    catchError((error: unknown) => of<Attempt<T>>({ ok: false, failure: classifyFailure(error) })),
  );
}

function nextStep<T>(
  previousFailures: number,
  attempt: Attempt<T>,
  policy: PollingPolicy,
  random?: () => number,
): Step<T> {
  const failures = attempt.ok ? 0 : previousFailures + 1;
  const retryAfter = attempt.ok ? null : attempt.failure.retryAfterSeconds;
  const delayMs = nextDelayMs(policy, failures, retryAfter, random);
  const at = new Date();
  const nextAt = new Date(at.getTime() + delayMs);
  const event: PollEvent<T> = attempt.ok
    ? { kind: 'success', value: attempt.value, at, nextAt }
    : { kind: 'failure', failure: attempt.failure, at, nextAt, consecutiveFailures: failures };
  return { event, failures, delayMs };
}
