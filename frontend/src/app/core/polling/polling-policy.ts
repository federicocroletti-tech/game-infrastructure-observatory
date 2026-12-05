import { InjectionToken } from '@angular/core';

export interface PollingPolicy {
  /** Pause between two successful polls. */
  readonly intervalMs: number;
  /** Delay after the first failure; it doubles with each consecutive failure. */
  readonly backoffBaseMs: number;
  /** Cap of the exponential backoff (a server Retry-After hint may exceed it). */
  readonly backoffMaxMs: number;
}

export const DEFAULT_POLLING_POLICY: PollingPolicy = {
  intervalMs: 30_000,
  backoffBaseMs: 5_000,
  backoffMaxMs: 300_000,
};

export const POLLING_POLICY = new InjectionToken<PollingPolicy>('POLLING_POLICY', {
  providedIn: 'root',
  factory: () => DEFAULT_POLLING_POLICY,
});

const MAX_EXPONENT = 30;

/**
 * Delay before the next attempt. `consecutiveFailures` counts failures since the last success.
 * `random` returns a value in [0, 1) and spreads retries by ±20% so that clients do not retry
 * in lockstep. A server `Retry-After` hint is honoured even when it exceeds the backoff cap.
 */
export function nextDelayMs(
  policy: PollingPolicy,
  consecutiveFailures: number,
  retryAfterSeconds: number | null = null,
  random: () => number = Math.random,
): number {
  if (consecutiveFailures <= 0) {
    return policy.intervalMs;
  }
  const exponent = Math.min(consecutiveFailures - 1, MAX_EXPONENT);
  const backoff = Math.min(policy.backoffMaxMs, policy.backoffBaseMs * 2 ** exponent);
  const jittered = Math.min(policy.backoffMaxMs, backoff * (0.8 + 0.4 * random()));
  const hinted = retryAfterSeconds === null ? 0 : retryAfterSeconds * 1000;
  return Math.round(Math.max(jittered, hinted));
}
