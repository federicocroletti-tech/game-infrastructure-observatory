// Mirrors observatory.schemas.metrics.

import type { LocalizedText } from './common';

export type GroupBy = 'platform' | 'check' | 'category' | 'region' | 'probe';

export type MetricSource = 'raw' | 'hourly_rollup';

export interface MetricsMeta {
  readonly start: string;
  readonly end: string;
  readonly bucket_seconds: number;
  readonly group_by: GroupBy;
  readonly source: MetricSource;
  readonly approximate_percentiles: boolean;
  readonly notes: LocalizedText[];
}

export interface LatencyPoint {
  readonly t: string;
  readonly avg_ms: number | null;
  readonly p50_ms: number | null;
  readonly p95_ms: number | null;
  readonly max_ms: number | null;
  readonly samples: number;
}

export interface LatencySummary {
  readonly avg_ms: number | null;
  readonly p50_ms: number | null;
  readonly p95_ms: number | null;
  readonly samples: number;
}

export interface LatencySeries {
  readonly key: string;
  readonly label: LocalizedText;
  readonly points: LatencyPoint[];
  readonly summary: LatencySummary;
}

export interface LatencyResponse {
  readonly meta: MetricsMeta;
  readonly series: LatencySeries[];
}

export interface AvailabilityPoint {
  readonly t: string;
  readonly availability_pct: number | null;
  readonly success: number;
  readonly failure: number;
  readonly inconclusive: number;
}

export interface AvailabilitySummary {
  readonly availability_pct: number | null;
  readonly success: number;
  readonly failure: number;
  readonly inconclusive: number;
}

export interface AvailabilitySeries {
  readonly key: string;
  readonly label: LocalizedText;
  readonly points: AvailabilityPoint[];
  readonly summary: AvailabilitySummary;
}

export interface AvailabilityResponse {
  readonly meta: MetricsMeta;
  readonly series: AvailabilitySeries[];
}

export interface ErrorPoint {
  readonly t: string;
  readonly total: number;
  readonly failures: number;
  readonly failure_rate_pct: number | null;
  readonly by_outcome: Readonly<Record<string, number>>;
}

export interface ErrorSummary {
  readonly total: number;
  readonly failures: number;
  readonly inconclusive: number;
  readonly failure_rate_pct: number | null;
  readonly by_outcome: Readonly<Record<string, number>>;
}

export interface ErrorSeries {
  readonly key: string;
  readonly label: LocalizedText;
  readonly points: ErrorPoint[];
  readonly summary: ErrorSummary;
}

export interface ErrorsResponse {
  readonly meta: MetricsMeta;
  readonly series: ErrorSeries[];
}
