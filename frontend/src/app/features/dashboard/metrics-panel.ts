import { Component, computed, inject, signal } from '@angular/core';
import {
  MatButtonToggle,
  MatButtonToggleChange,
  MatButtonToggleGroup,
} from '@angular/material/button-toggle';
import type { EChartsCoreOption } from 'echarts/core';
import { Observable, forkJoin } from 'rxjs';

import { ObservatoryApi } from '../../core/api/observatory-api';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { LanguageService } from '../../core/i18n/language';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import { Translator } from '../../core/i18n/translator';
import type { LocalizedText } from '../../core/models/common';
import type {
  AvailabilityResponse,
  ErrorsResponse,
  GroupBy,
  LatencyResponse,
} from '../../core/models/metrics';
import { polledResourceWith } from '../../core/polling/polled-resource';
import { isCheckOutcome, outcomeKey } from '../../core/status/status-presentation';
import { ChartCard } from '../../shared/ui/chart-card';
import { ErrorState } from '../../shared/ui/error-state';
import { FilterOption, FilterSelect } from '../../shared/ui/filter-select';
import { oneOf } from '../../shared/ui/option-values';
import {
  LatencyMetric,
  availabilityComparison,
  availabilityOption,
  comparisonOption,
  errorsOption,
  latencyComparison,
  latencyOption,
} from './metrics/chart-options';
import {
  BUCKET_OPTIONS,
  BucketKey,
  GROUP_BY_OPTIONS,
  MetricsSelection,
  RANGE_OPTIONS,
  RangeKey,
  bucketChoices,
  bucketKey,
  coerceBucket,
  groupByKey,
  metricSourceKey,
  metricsQuery,
  rangeKey,
} from './metrics/metrics-selection';

interface MetricsBundle {
  readonly latency: LatencyResponse;
  readonly availability: AvailabilityResponse;
  readonly errors: ErrorsResponse;
}

const LATENCY_METRICS: readonly LatencyMetric[] = ['avg_ms', 'p50_ms', 'p95_ms', 'max_ms'];

const LATENCY_METRIC_KEYS: Readonly<Record<LatencyMetric, TranslationKey>> = {
  avg_ms: 'metric.avg_ms',
  p50_ms: 'metric.p50_ms',
  p95_ms: 'metric.p95_ms',
  max_ms: 'metric.max_ms',
};

/**
 * Section C: latency, availability and failures over time, plus comparisons by the selected grouping.
 * Each poll recomputes the time window, so the charts always end at the latest minute.
 */
@Component({
  selector: 'app-metrics-panel',
  imports: [
    ChartCard,
    ErrorState,
    FilterSelect,
    LocalizedPipe,
    MatButtonToggle,
    MatButtonToggleGroup,
    TranslatePipe,
  ],
  templateUrl: './metrics-panel.html',
  styleUrl: './metrics-panel.scss',
})
export class MetricsPanel {
  private readonly api = inject(ObservatoryApi);
  private readonly languages = inject(LanguageService);
  private readonly translator = inject(Translator);

  protected readonly rangeChoices = computed(() =>
    RANGE_OPTIONS.map((option) => ({
      value: option.key,
      label: this.translator.t(rangeKey(option.key)),
    })),
  );
  protected readonly groupOptions = computed<FilterOption[]>(() =>
    GROUP_BY_OPTIONS.map((groupBy) => ({
      value: groupBy,
      label: this.translator.t(groupByKey(groupBy)),
    })),
  );
  protected readonly latencyOptions = computed<FilterOption[]>(() =>
    LATENCY_METRICS.map((metric) => ({
      value: metric,
      label: this.translator.t(LATENCY_METRIC_KEYS[metric]),
    })),
  );
  protected readonly bucketOptions = computed<FilterOption[]>(() =>
    bucketChoices(this.range()).map((option) => ({
      value: option.key,
      label: this.translator.t(bucketKey(option.key)),
    })),
  );

  protected readonly range = signal<RangeKey>('24h');
  protected readonly bucket = signal<BucketKey>('auto');
  protected readonly groupBy = signal<GroupBy>('platform');
  protected readonly latencyMetric = signal<LatencyMetric>('p95_ms');

  private readonly selection = computed<MetricsSelection>(() => ({
    range: this.range(),
    bucket: this.bucket(),
    groupBy: this.groupBy(),
  }));

  protected readonly metrics = polledResourceWith(
    () => this.selection(),
    (selection) => this.load(selection),
  );

  protected readonly sourceKey = computed<TranslationKey | null>(() => {
    const data = this.metrics.data();
    return data ? metricSourceKey(data.latency.meta.source) : null;
  });

  /** Notes from the three responses, de-duplicated because the same caveat is sent with several series. */
  protected readonly notes = computed<LocalizedText[]>(() => {
    const data = this.metrics.data();
    if (!data) {
      return [];
    }
    const unique = new Map<string, LocalizedText>();
    for (const note of [
      ...data.latency.meta.notes,
      ...data.availability.meta.notes,
      ...data.errors.meta.notes,
    ]) {
      unique.set(note.en, note);
    }
    return [...unique.values()];
  });

  protected readonly latencyChart = computed<EChartsCoreOption | null>(() => {
    const data = this.metrics.data();
    return data && data.latency.series.length > 0
      ? latencyOption(data.latency, this.latencyMetric(), this.languages.language())
      : null;
  });

  protected readonly availabilityChart = computed<EChartsCoreOption | null>(() => {
    const data = this.metrics.data();
    return data && data.availability.series.length > 0
      ? availabilityOption(data.availability, this.languages.language())
      : null;
  });

  protected readonly errorsChart = computed<EChartsCoreOption | null>(() => {
    const data = this.metrics.data();
    return data && data.errors.series.length > 0
      ? errorsOption(data.errors, (outcome) =>
          isCheckOutcome(outcome) ? this.translator.t(outcomeKey(outcome)) : outcome,
        )
      : null;
  });

  protected readonly availabilityComparisonChart = computed<EChartsCoreOption | null>(() => {
    const data = this.metrics.data();
    return data && data.availability.series.length > 0
      ? comparisonOption(
          availabilityComparison(data.availability, this.languages.language()),
          '%',
          100,
        )
      : null;
  });

  protected readonly latencyComparisonChart = computed<EChartsCoreOption | null>(() => {
    const data = this.metrics.data();
    return data && data.latency.series.length > 0
      ? comparisonOption(latencyComparison(data.latency, this.languages.language()), 'ms', null)
      : null;
  });

  protected setRange(event: MatButtonToggleChange): void {
    const range = oneOf(
      RANGE_OPTIONS.map((option) => option.key),
      event.value,
      this.range(),
    );
    this.range.set(range);
    this.bucket.update((current) => coerceBucket(range, current));
  }

  protected setBucket(value: string | null): void {
    this.bucket.set(
      oneOf(
        BUCKET_OPTIONS.map((option) => option.key),
        value,
        'auto',
      ),
    );
  }

  protected setGroupBy(value: string | null): void {
    this.groupBy.set(oneOf(GROUP_BY_OPTIONS, value, 'platform'));
  }

  protected setLatencyMetric(value: string | null): void {
    this.latencyMetric.set(oneOf(LATENCY_METRICS, value, 'p95_ms'));
  }

  private load(selection: MetricsSelection): Observable<MetricsBundle> {
    const query = metricsQuery(selection, new Date());
    return forkJoin({
      latency: this.api.latency(query),
      availability: this.api.availability(query),
      errors: this.api.errors(query),
    });
  }
}
