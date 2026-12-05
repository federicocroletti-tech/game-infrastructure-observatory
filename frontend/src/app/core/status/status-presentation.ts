import type { TranslationKey } from '../i18n/dictionary';
import {
  CHECK_OUTCOMES,
  COMPONENT_CATEGORIES,
  CheckOutcome,
  ComponentCategory,
  Freshness,
  HealthStatus,
  StatusReadingOut,
} from '../models/common';

/** Display order from the healthiest to the least known state. */
export const STATUS_ORDER: readonly HealthStatus[] = [
  'operational',
  'degraded',
  'partial_outage',
  'major_outage',
  'maintenance',
  'unknown',
];

export interface ReadingView {
  readonly status: HealthStatus;
  readonly freshness: Freshness;
  readonly stale: boolean;
  readonly ageSeconds: number | null;
}

/**
 * Presentation of one reading. Missing data and `freshness: unavailable` are always `unknown`, so
 * an absence of data is never shown as operational. A stale reading keeps its last known status
 * but is flagged, so it is never presented as live.
 */
export function viewOfReading(reading: StatusReadingOut | null | undefined): ReadingView {
  if (!reading || reading.freshness === 'unavailable') {
    return { status: 'unknown', freshness: 'unavailable', stale: false, ageSeconds: null };
  }
  return {
    status: reading.status,
    freshness: reading.freshness,
    stale: reading.freshness === 'stale',
    ageSeconds: reading.age_seconds,
  };
}

export function isCheckOutcome(value: string): value is CheckOutcome {
  return (CHECK_OUTCOMES as readonly string[]).includes(value);
}

/** Synthetic outcomes that describe the probe rather than the platform. */
export function isInconclusive(outcome: CheckOutcome | null): boolean {
  return (
    outcome === 'untrusted_certificate' ||
    outcome === 'blocked' ||
    outcome === 'rate_limited' ||
    outcome === 'probe_error'
  );
}

export function statusKey(status: HealthStatus): TranslationKey {
  return `status.${status}`;
}

export function freshnessKey(freshness: Freshness): TranslationKey {
  return `freshness.${freshness}`;
}

export function categoryKey(category: ComponentCategory): TranslationKey {
  return `category.${category}`;
}

export function isComponentCategory(value: string): value is ComponentCategory {
  return (COMPONENT_CATEGORIES as readonly string[]).includes(value);
}

/** Label key for a category name received as free text; null when the category is unknown. */
export function componentCategoryKey(value: string): TranslationKey | null {
  return isComponentCategory(value) ? categoryKey(value) : null;
}

export function outcomeKey(outcome: CheckOutcome): TranslationKey {
  return `outcome.${outcome}`;
}
