import { Component, computed, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import { Translator } from '../../core/i18n/translator';
import {
  COMPONENT_CATEGORIES,
  ComponentCategory,
  ComponentSource,
  HEALTH_STATUSES,
  HealthStatus,
} from '../../core/models/common';
import { polledResourceWith } from '../../core/polling/polled-resource';
import { categoryKey, statusKey } from '../../core/status/status-presentation';
import { CategoryRow } from '../../shared/status/category-row';
import { SourceInfo } from '../../shared/status/source-info';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';
import { FilterOption, FilterSelect } from '../../shared/ui/filter-select';
import { optionalOneOf } from '../../shared/ui/option-values';
import { Pager } from '../../shared/ui/pager';
import { ReadingStatus } from '../../shared/ui/reading-status';
import { ComponentTable } from './component-table';

const PAGE_SIZE = 25;
const COMPONENT_SOURCES: readonly ComponentSource[] = ['official', 'synthetic'];

interface ComponentFilters {
  readonly category: ComponentCategory | null;
  readonly source: ComponentSource | null;
  readonly status: HealthStatus | null;
  readonly offset: number;
}

/** A platform: headline status, categories, what needs attention, and every component and check. */
@Component({
  selector: 'app-platform-detail-page',
  imports: [
    CategoryRow,
    ComponentTable,
    EmptyState,
    ErrorState,
    FilterSelect,
    Pager,
    ReadingStatus,
    RouterLink,
    SourceInfo,
    TranslatePipe,
  ],
  templateUrl: './platform-detail.page.html',
  styleUrl: './platform-detail.page.scss',
})
export class PlatformDetailPage {
  readonly id = input.required<string>();

  private readonly api = inject(ObservatoryApi);
  private readonly translator = inject(Translator);

  protected readonly pageSize = PAGE_SIZE;

  protected readonly detail = polledResourceWith(
    () => this.id(),
    (id) => this.api.platform(id),
  );

  protected readonly filters = signal<ComponentFilters>({
    category: null,
    source: null,
    status: null,
    offset: 0,
  });

  protected readonly components = polledResourceWith(
    () => ({ id: this.id(), ...this.filters() }),
    (query) =>
      this.api.components(query.id, {
        category: query.category,
        source: query.source,
        status: query.status,
        limit: PAGE_SIZE,
        offset: query.offset,
      }),
  );

  protected readonly categoryOptions = computed<FilterOption[]>(() =>
    COMPONENT_CATEGORIES.map((category) => ({
      value: category,
      label: this.translator.t(categoryKey(category)),
    })),
  );
  protected readonly sourceOptions = computed<FilterOption[]>(() =>
    COMPONENT_SOURCES.map((source) => ({
      value: source,
      label: this.translator.t(`componentSource.${source}`),
    })),
  );
  protected readonly statusOptions = computed<FilterOption[]>(() =>
    HEALTH_STATUSES.map((status) => ({ value: status, label: this.translator.t(statusKey(status)) })),
  );

  protected setCategory(value: string | null): void {
    this.filters.update((current) => ({
      ...current,
      category: optionalOneOf(COMPONENT_CATEGORIES, value),
      offset: 0,
    }));
  }

  protected setSource(value: string | null): void {
    this.filters.update((current) => ({
      ...current,
      source: optionalOneOf(COMPONENT_SOURCES, value),
      offset: 0,
    }));
  }

  protected setStatus(value: string | null): void {
    this.filters.update((current) => ({
      ...current,
      status: optionalOneOf(HEALTH_STATUSES, value),
      offset: 0,
    }));
  }

  protected setOffset(offset: number): void {
    this.filters.update((current) => ({ ...current, offset }));
  }
}
