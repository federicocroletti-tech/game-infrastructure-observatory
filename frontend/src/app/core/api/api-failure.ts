import { HttpErrorResponse } from '@angular/common/http';

export type FailureKind =
  | 'unreachable'
  | 'database_unavailable'
  | 'rate_limited'
  | 'server'
  | 'client'
  | 'unexpected';

export interface ApiFailure {
  readonly kind: FailureKind;
  /** HTTP status, or null when no response was received. */
  readonly status: number | null;
  /** Backend error code, e.g. `database_unavailable` or `incident_not_found`. */
  readonly code: string | null;
  readonly requestId: string | null;
  readonly retryAfterSeconds: number | null;
}

interface ErrorEnvelope {
  readonly code: string;
  readonly requestId: string | null;
}

/** Reads `{"error": {"code", "request_id", ...}}`; HTML from a proxy or empty bodies yield null. */
export function parseErrorEnvelope(body: unknown): ErrorEnvelope | null {
  if (typeof body !== 'object' || body === null || !('error' in body)) {
    return null;
  }
  const error: unknown = body.error;
  if (
    typeof error !== 'object' ||
    error === null ||
    !('code' in error) ||
    typeof error.code !== 'string'
  ) {
    return null;
  }
  const requestId =
    'request_id' in error && typeof error.request_id === 'string' ? error.request_id : null;
  return { code: error.code, requestId };
}

/** Parses the delta-seconds form of `Retry-After`, the only form the backend sends. */
export function parseRetryAfter(value: string | null): number | null {
  const trimmed = value?.trim() ?? '';
  return /^\d+$/.test(trimmed) ? Number(trimmed) : null;
}

function kindOf(status: number, code: string | null): FailureKind {
  // 0 = no response (DNS, refused, CORS, offline); 502/504 = a gateway could not reach the API.
  if (status === 0 || status === 502 || status === 504) {
    return 'unreachable';
  }
  if (status === 503 && code === 'database_unavailable') {
    return 'database_unavailable';
  }
  if (status === 429) {
    return 'rate_limited';
  }
  if (status >= 500) {
    return 'server';
  }
  if (status >= 400) {
    return 'client';
  }
  return 'unexpected';
}

/** Maps any error thrown by HttpClient (or elsewhere) to the failure category shown to the user. */
export function classifyFailure(error: unknown): ApiFailure {
  if (!(error instanceof HttpErrorResponse)) {
    return { kind: 'unexpected', status: null, code: null, requestId: null, retryAfterSeconds: null };
  }
  const envelope = parseErrorEnvelope(error.error);
  const code = envelope?.code ?? null;
  return {
    kind: kindOf(error.status, code),
    status: error.status === 0 ? null : error.status,
    code,
    requestId: envelope?.requestId ?? null,
    retryAfterSeconds: parseRetryAfter(error.headers.get('Retry-After')),
  };
}
