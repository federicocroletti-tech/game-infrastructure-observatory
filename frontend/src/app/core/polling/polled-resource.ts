import { DestroyRef, Signal, effect, inject, signal, untracked } from '@angular/core';
import { Observable, Subscription } from 'rxjs';

import { ApiFailure } from '../api/api-failure';
import { ConnectionStatus } from '../connection/connection-status';
import { pollStream } from './poll-stream';
import { POLLING_POLICY } from './polling-policy';
import { PageVisibility } from './page-visibility';

export interface PolledResource<T> {
  /** Last successful response. It is kept while later attempts fail. */
  readonly data: Signal<T | undefined>;
  /** Failure of the most recent attempt, or null when it succeeded. */
  readonly error: Signal<ApiFailure | null>;
  /** True until the first attempt for the current parameters has finished. */
  readonly loading: Signal<boolean>;
  readonly lastUpdatedAt: Signal<Date | null>;
  readonly nextAttemptAt: Signal<Date | null>;
  refresh(): void;
}

/** A resource that polls `load` for the lifetime of the calling component or service. */
export function polledResource<T>(load: () => Observable<T>): PolledResource<T> {
  return polledResourceWith(
    () => null,
    () => load(),
  );
}

/**
 * Like `polledResource`, but restarts (and clears stale data) whenever `params()` changes.
 * Polling pauses while the page is hidden and resumes with an immediate attempt.
 * Must be called in an injection context (a component or service field initializer).
 */
export function polledResourceWith<P, T>(
  params: () => P,
  load: (params: P) => Observable<T>,
): PolledResource<T> {
  const policy = inject(POLLING_POLICY);
  const visibility = inject(PageVisibility);
  const connection = inject(ConnectionStatus);
  const source = {};

  const data = signal<T | undefined>(undefined);
  const error = signal<ApiFailure | null>(null);
  const loading = signal(true);
  const lastUpdatedAt = signal<Date | null>(null);
  const nextAttemptAt = signal<Date | null>(null);
  const restarts = signal(0);
  let subscription: Subscription | null = null;
  let activeParams: string | null = null;

  const stop = (): void => {
    subscription?.unsubscribe();
    subscription = null;
  };

  effect(() => {
    const visible = visibility.visible();
    const current = params();
    restarts();
    untracked(() => {
      stop();
      const key = String(JSON.stringify(current));
      if (key !== activeParams) {
        activeParams = key;
        data.set(undefined);
        error.set(null);
        loading.set(true);
      }
      if (!visible) {
        return;
      }
      subscription = pollStream(() => load(current), policy).subscribe((event) => {
        nextAttemptAt.set(event.nextAt);
        if (event.kind === 'success') {
          data.set(event.value);
          error.set(null);
          loading.set(false);
          lastUpdatedAt.set(event.at);
          connection.reportSuccess(source, event.at);
        } else {
          error.set(event.failure);
          loading.set(false);
          connection.reportFailure(source, event.failure, event.nextAt);
        }
      });
    });
  });

  inject(DestroyRef).onDestroy(() => {
    stop();
    connection.forget(source);
  });

  return {
    data: data.asReadonly(),
    error: error.asReadonly(),
    loading: loading.asReadonly(),
    lastUpdatedAt: lastUpdatedAt.asReadonly(),
    nextAttemptAt: nextAttemptAt.asReadonly(),
    refresh: () => restarts.update((count) => count + 1),
  };
}
