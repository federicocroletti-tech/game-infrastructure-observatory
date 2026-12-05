import { Component, computed, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DateTimePipe } from '../../core/format/format.pipes';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { TranslationKey } from '../../core/i18n/dictionary';
import type { IncidentOut } from '../../core/models/incidents';
import { incidentKindKey, incidentSourceKey, incidentStatusKey } from './incident-labels';
import { DurationText } from './duration-text';
import { categoryKey } from '../../core/status/status-presentation';

/** Compact incident entry for lists: title, platform, source, status, timing and affected categories. */
@Component({
  selector: 'app-incident-summary',
  imports: [DateTimePipe, DurationText, LocalizedPipe, RouterLink, TranslatePipe],
  template: `
    <article class="incident-summary">
      <header>
        <a class="title" [routerLink]="['/incidents', incident().id]">
          {{ incident().title_i18n | localized: incident().title }}
        </a>
        <span class="badge badge-neutral">{{ kindKey() | t }}</span>
        @if (statusKey(); as key) {
          <span class="badge badge-neutral">{{ key | t }}</span>
        } @else {
          <span class="badge badge-neutral">{{ incident().status }}</span>
        }
      </header>
      <p class="meta muted">
        {{ incident().platform_name }} · {{ sourceKey() | t }} · {{ incident().source_label }}
      </p>
      <p class="meta">
        {{ 'incidents.started' | t }}: {{ incident().started_at | dateTime }}
        · <app-duration-text [incident]="incident()" />
      </p>
      <p class="categories">
        @for (category of categories(); track category.value) {
          <span class="chip">{{ category.label | t }}</span>
        }
      </p>
    </article>
  `,
  styles: `
    .incident-summary {
      display: grid;
      gap: 0.35rem;
      padding: 0.75rem 0;
      border-top: 1px solid var(--mat-sys-outline-variant);
    }

    header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.4rem;
    }

    .title {
      font-weight: 500;
    }

    .meta {
      margin: 0;
      font-size: 0.875rem;
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }

    .categories {
      display: flex;
      flex-wrap: wrap;
      gap: 0.3rem;
      margin: 0;
    }

    .chip {
      padding: 0.1rem 0.5rem;
      border-radius: 999px;
      background: var(--mat-sys-secondary-container);
      font-size: 0.75rem;
    }
  `,
})
export class IncidentSummary {
  readonly incident = input.required<IncidentOut>();

  protected readonly kindKey = computed<TranslationKey>(() => incidentKindKey(this.incident().kind));
  protected readonly sourceKey = computed<TranslationKey>(() =>
    incidentSourceKey(this.incident().source),
  );
  protected readonly statusKey = computed(() => incidentStatusKey(this.incident().status));
  protected readonly categories = computed(() =>
    this.incident().affected_categories.map((value) => ({
      value,
      label: categoryKey(value),
    })),
  );
}
