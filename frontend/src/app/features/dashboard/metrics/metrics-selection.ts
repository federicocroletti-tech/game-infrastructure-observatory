import type { TranslationKey } from '../../../core/i18n/dictionary';
import type { MetricsQuery } from '../../../core/api/observatory-api';
import type { GroupBy, MetricSource } from '../../../core/models/metrics';

export const RANGE_OPTIONS = [
  { key: '1h', seconds: 3_600 },
  { key: '6h', seconds: 21_600 },
  { key: '24h', seconds: 86_400 },
  { key: '7d', seconds: 604_800 },
  { key: '30d', seconds: 2_592_000 },
] as const;
export type RangeKey = (typeof RANGE_OPTIONS)[number]['key'];

export const BUCKET_OPTIONS = [
  { key: 'auto', seconds: null },
  { key: '1m', seconds: 60 },
  { key: '5m', seconds: 300 },
  { key: '15m', seconds: 900 },
  { key: '1h', seconds: 3_600 },
  { key: '6h', seconds: 21_600 },
  { key: '1d', seconds: 86_400 },
] as const;
export type BucketKey = (typeof BUCKET_OPTIONS)[number]['key'];
export type BucketOption = (typeof BUCKET_OPTIONS)[number];

export const GROUP_BY_OPTIONS: readonly GroupBy[] = [
  'platform',
  'category',
  'region',
  'check',
  'probe',
];

/** The metrics service returns at most this many points per series (MAX_POINTS on the backend). */
const MAX_POINTS = 1_500;

export interface MetricsSelection {
  readonly range: RangeKey;
  readonly bucket: BucketKey;
  readonly groupBy: GroupBy;
}

export function rangeSeconds(range: RangeKey): number {
  return RANGE_OPTIONS.find((option) => option.key === range)?.seconds ?? 86_400;
}

/** Bucket sizes that keep the series within the point limit. "Automatic" is always offered. */
export function bucketChoices(range: RangeKey): readonly BucketOption[] {
  const span = rangeSeconds(range);
  return BUCKET_OPTIONS.filter(
    (option) => option.seconds === null || span / option.seconds <= MAX_POINTS,
  );
}

/** Keeps the chosen bucket when it is still valid for the range, otherwise falls back to automatic. */
export function coerceBucket(range: RangeKey, bucket: BucketKey): BucketKey {
  return bucketChoices(range).some((option) => option.key === bucket) ? bucket : 'auto';
}

/** The window is computed at request time, so every poll covers the latest minutes. */
export function metricsQuery(selection: MetricsSelection, now: Date): MetricsQuery {
  const bucket = BUCKET_OPTIONS.find((option) => option.key === selection.bucket);
  return {
    from: new Date(now.getTime() - rangeSeconds(selection.range) * 1_000).toISOString(),
    to: now.toISOString(),
    group_by: selection.groupBy,
    bucket_seconds: bucket?.seconds ?? null,
  };
}

export function rangeKey(range: RangeKey): TranslationKey {
  return `range.${range}`;
}

export function bucketKey(bucket: BucketKey): TranslationKey {
  return `bucket.${bucket}`;
}

export function groupByKey(groupBy: GroupBy): TranslationKey {
  return `groupBy.${groupBy}`;
}

export function metricSourceKey(source: MetricSource): TranslationKey {
  return `metrics.source.${source}`;
}
