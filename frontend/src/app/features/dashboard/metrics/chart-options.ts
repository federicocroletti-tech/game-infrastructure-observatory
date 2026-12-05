import type { EChartsCoreOption } from 'echarts/core';

import type { Language } from '../../../core/i18n/language';
import { pickLocalized } from '../../../core/i18n/translate';
import type {
  AvailabilityResponse,
  ErrorsResponse,
  LatencyResponse,
} from '../../../core/models/metrics';

export type LatencyMetric = 'avg_ms' | 'p50_ms' | 'p95_ms' | 'max_ms';

export interface ComparisonItem {
  readonly name: string;
  readonly value: number | null;
}

const LINE_GRID = { left: 56, right: 16, top: 40, bottom: 32, containLabel: true };
const BAR_GRID = { left: 8, right: 48, top: 16, bottom: 24, containLabel: true };

// Empty buckets arrive as explicit nulls; `connectNulls: false` draws them as gaps.
export function latencyOption(
  response: LatencyResponse,
  metric: LatencyMetric,
  language: Language,
): EChartsCoreOption {
  return {
    grid: LINE_GRID,
    tooltip: { trigger: 'axis' },
    legend: { type: 'scroll', top: 0 },
    xAxis: { type: 'time' },
    yAxis: { type: 'value', name: 'ms', min: 0 },
    series: response.series.map((series) => ({
      name: pickLocalized(series.label, language, series.key),
      type: 'line',
      showSymbol: false,
      connectNulls: false,
      data: series.points.map((point) => [Date.parse(point.t), point[metric]]),
    })),
  };
}

export function availabilityOption(
  response: AvailabilityResponse,
  language: Language,
): EChartsCoreOption {
  return {
    grid: LINE_GRID,
    tooltip: { trigger: 'axis' },
    legend: { type: 'scroll', top: 0 },
    xAxis: { type: 'time' },
    yAxis: { type: 'value', name: '%', min: 0, max: 100 },
    series: response.series.map((series) => ({
      name: pickLocalized(series.label, language, series.key),
      type: 'line',
      showSymbol: false,
      connectNulls: false,
      data: series.points.map((point) => [Date.parse(point.t), point.availability_pct]),
    })),
  };
}

/** Failures per outcome, stacked per bucket and summed over the series of the selected grouping. */
export function errorsOption(
  response: ErrorsResponse,
  outcomeLabel: (outcome: string) => string,
): EChartsCoreOption {
  const totals = new Map<number, Map<string, number>>();
  for (const series of response.series) {
    for (const point of series.points) {
      const time = Date.parse(point.t);
      const row = totals.get(time) ?? new Map<string, number>();
      for (const [outcome, count] of Object.entries(point.by_outcome)) {
        row.set(outcome, (row.get(outcome) ?? 0) + count);
      }
      totals.set(time, row);
    }
  }
  const times = [...totals.keys()].sort((a, b) => a - b);
  const outcomes = new Set<string>();
  for (const row of totals.values()) {
    for (const outcome of row.keys()) {
      outcomes.add(outcome);
    }
  }
  return {
    grid: LINE_GRID,
    tooltip: { trigger: 'axis' },
    legend: { type: 'scroll', top: 0 },
    xAxis: { type: 'time' },
    yAxis: { type: 'value', min: 0 },
    series: [...outcomes].sort().map((outcome) => ({
      name: outcomeLabel(outcome),
      type: 'bar',
      stack: 'failures',
      data: times.map((time) => [time, totals.get(time)?.get(outcome) ?? 0]),
    })),
  };
}

export function comparisonOption(
  items: readonly ComparisonItem[],
  axisName: string,
  max: number | null,
): EChartsCoreOption {
  return {
    grid: BAR_GRID,
    tooltip: { trigger: 'item' },
    xAxis: { type: 'value', name: axisName, min: 0, max: max ?? undefined },
    yAxis: { type: 'category', inverse: true, data: items.map((item) => item.name) },
    series: [
      {
        type: 'bar',
        data: items.map((item) => item.value),
        label: { show: true, position: 'right' },
      },
    ],
  };
}

export function availabilityComparison(
  response: AvailabilityResponse,
  language: Language,
): ComparisonItem[] {
  return response.series.map((series) => ({
    name: pickLocalized(series.label, language, series.key),
    value: series.summary.availability_pct,
  }));
}

export function latencyComparison(response: LatencyResponse, language: Language): ComparisonItem[] {
  return response.series.map((series) => ({
    name: pickLocalized(series.label, language, series.key),
    value: series.summary.p95_ms,
  }));
}
