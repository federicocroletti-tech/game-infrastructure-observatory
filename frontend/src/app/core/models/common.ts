// Mirrors observatory.domain.enums, observatory.domain.i18n and observatory.schemas.common.

export const HEALTH_STATUSES = [
  'operational',
  'degraded',
  'partial_outage',
  'major_outage',
  'maintenance',
  'unknown',
] as const;
export type HealthStatus = (typeof HEALTH_STATUSES)[number];

export const FRESHNESS_VALUES = ['live', 'stale', 'unavailable'] as const;
export type Freshness = (typeof FRESHNESS_VALUES)[number];

export type StatusBasis = 'official' | 'synthetic' | 'none';

export const COMPONENT_CATEGORIES = [
  'web',
  'api',
  'login',
  'multiplayer',
  'store',
  'downloads',
  'social',
  'payments',
  'status_page',
  'other',
] as const;
export type ComponentCategory = (typeof COMPONENT_CATEGORIES)[number];

export type ComponentSource = 'official' | 'synthetic';

export type SourceKind = 'statuspage_api' | 'synthetic_only';

export const CHECK_OUTCOMES = [
  'success',
  'http_error',
  'timeout',
  'dns_error',
  'connection_error',
  'tls_error',
  'protocol_error',
  'content_mismatch',
  'untrusted_certificate',
  'blocked',
  'rate_limited',
  'probe_error',
] as const;
export type CheckOutcome = (typeof CHECK_OUTCOMES)[number];

export interface LocalizedText {
  readonly en: string;
  readonly it: string;
}

export interface Page<T> {
  readonly items: T[];
  readonly total: number;
  readonly limit: number;
  readonly offset: number;
}

export interface StatusReadingOut {
  readonly status: HealthStatus;
  readonly freshness: Freshness;
  readonly basis: StatusBasis;
  readonly checked_at: string | null;
  readonly age_seconds: number | null;
}

export interface ErrorBody {
  readonly code: string;
  readonly message: string;
  readonly request_id: string | null;
  readonly details?: unknown;
}

export interface ErrorResponse {
  readonly error: ErrorBody;
}
