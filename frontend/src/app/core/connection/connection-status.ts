import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';

import { ApiFailure } from '../api/api-failure';

export interface ConnectionIssue {
  readonly failure: ApiFailure;
  readonly nextAttemptAt: Date | null;
}

const SEVERITY: Readonly<Record<ApiFailure['kind'], number>> = {
  unreachable: 5,
  database_unavailable: 4,
  server: 3,
  unexpected: 3,
  rate_limited: 2,
  client: 1,
};

/** The issue that should be shown: a missing backend outranks a database outage, and so on. */
export function mostSevere(issues: readonly ConnectionIssue[]): ConnectionIssue | null {
  let worst: ConnectionIssue | null = null;
  for (const issue of issues) {
    if (worst === null || SEVERITY[issue.failure.kind] > SEVERITY[worst.failure.kind]) {
      worst = issue;
    }
  }
  return worst;
}

/** Aggregates the health of every polled resource into one banner state and one "last update". */
@Injectable({ providedIn: 'root' })
export class ConnectionStatus {
  private readonly issuesBySource = signal<ReadonlyMap<object, ConnectionIssue>>(new Map());
  private readonly lastSuccess = signal<Date | null>(null);

  readonly lastSuccessAt = this.lastSuccess.asReadonly();
  readonly issue = computed(() => mostSevere([...this.issuesBySource().values()]));

  constructor() {
    inject(DestroyRef).onDestroy(() => this.issuesBySource.set(new Map()));
  }

  reportSuccess(source: object, at: Date): void {
    const previous = this.lastSuccess();
    if (previous === null || at.getTime() > previous.getTime()) {
      this.lastSuccess.set(at);
    }
    this.remove(source);
  }

  reportFailure(source: object, failure: ApiFailure, nextAttemptAt: Date | null): void {
    // A 4xx answer means the backend is reachable; the page shows that error itself.
    if (failure.kind === 'client') {
      this.remove(source);
      return;
    }
    this.issuesBySource.update((issues) => new Map(issues).set(source, { failure, nextAttemptAt }));
  }

  forget(source: object): void {
    this.remove(source);
  }

  private remove(source: object): void {
    this.issuesBySource.update((issues) => {
      if (!issues.has(source)) {
        return issues;
      }
      const next = new Map(issues);
      next.delete(source);
      return next;
    });
  }
}
