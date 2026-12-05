const NO_VALUE = '—';

type DurationUnit = 'day' | 'hour' | 'minute' | 'second';

const formatters = new Map<string, Intl.NumberFormat>();

function unitFormat(locale: string, unit: string, digits: number): Intl.NumberFormat {
  const cacheKey = `${locale}|${unit}|${digits}`;
  let formatter = formatters.get(cacheKey);
  if (!formatter) {
    formatter = new Intl.NumberFormat(locale, {
      style: 'unit',
      unit,
      unitDisplay: 'short',
      maximumFractionDigits: digits,
    });
    formatters.set(cacheKey, formatter);
  }
  return formatter;
}

function isFiniteNumber(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

/** Two most significant non-zero units, e.g. "2 min 5 sec" or "1 h 5 min" (Italian: "2 min 5 s"). */
export function formatDuration(seconds: number | null | undefined, locale: string): string {
  if (!isFiniteNumber(seconds)) {
    return NO_VALUE;
  }
  const total = Math.max(0, Math.round(seconds));
  const units: { amount: number; unit: DurationUnit }[] = [
    { amount: Math.floor(total / 86_400), unit: 'day' },
    { amount: Math.floor((total % 86_400) / 3_600), unit: 'hour' },
    { amount: Math.floor((total % 3_600) / 60), unit: 'minute' },
    { amount: total % 60, unit: 'second' },
  ];
  const significant = units.filter((part) => part.amount > 0).slice(0, 2);
  const parts = significant.length > 0 ? significant : [{ amount: 0, unit: 'second' as const }];
  return parts.map((part) => unitFormat(locale, part.unit, 0).format(part.amount)).join(' ');
}

const relativeFormatters = new Map<string, Intl.RelativeTimeFormat>();

function relativeFormat(locale: string): Intl.RelativeTimeFormat {
  let formatter = relativeFormatters.get(locale);
  if (!formatter) {
    formatter = new Intl.RelativeTimeFormat(locale, { numeric: 'always', style: 'long' });
    relativeFormatters.set(locale, formatter);
  }
  return formatter;
}

/** How long ago something was confirmed, e.g. "3 minutes ago" or "3 minuti fa". */
export function formatAge(seconds: number | null | undefined, locale: string): string {
  if (!isFiniteNumber(seconds)) {
    return NO_VALUE;
  }
  const age = Math.max(0, seconds);
  const relative = relativeFormat(locale);
  if (age < 60) {
    return relative.format(-Math.floor(age), 'second');
  }
  if (age < 3_600) {
    return relative.format(-Math.floor(age / 60), 'minute');
  }
  if (age < 86_400) {
    return relative.format(-Math.floor(age / 3_600), 'hour');
  }
  return relative.format(-Math.floor(age / 86_400), 'day');
}

export function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) {
    return NO_VALUE;
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return NO_VALUE;
  }
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

export function formatClockTime(date: Date, locale: string): string {
  return new Intl.DateTimeFormat(locale, { timeStyle: 'medium' }).format(date);
}

export function formatMilliseconds(value: number | null | undefined, locale: string): string {
  return isFiniteNumber(value) ? unitFormat(locale, 'millisecond', 0).format(value) : NO_VALUE;
}

/** Expects a value already expressed in percent (e.g. 99.5 for 99.5%). */
export function formatPercent(value: number | null | undefined, locale: string): string {
  return isFiniteNumber(value) ? unitFormat(locale, 'percent', 2).format(value) : NO_VALUE;
}

export function formatCount(value: number | null | undefined, locale: string): string {
  return isFiniteNumber(value) ? new Intl.NumberFormat(locale).format(value) : NO_VALUE;
}
