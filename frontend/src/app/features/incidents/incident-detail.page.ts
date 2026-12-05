import { Component, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { DateTimePipe } from '../../core/format/format.pipes';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { polledResourceWith } from '../../core/polling/polled-resource';
import {
  impactKey,
  incidentKindKey,
  incidentSourceKey,
  incidentStatusKey,
} from '../../shared/incidents/incident-labels';
import { DurationText } from '../../shared/incidents/duration-text';
import { ErrorState } from '../../shared/ui/error-state';

@Component({
  selector: 'app-incident-detail-page',
  imports: [DateTimePipe, DurationText, ErrorState, LocalizedPipe, RouterLink, TranslatePipe],
  template: `
    <p>
      <a routerLink="/incidents">{{ 'incidents.title' | t }}</a>
    </p>
    @if (incident.data(); as item) {
      <header class="page-head">
        <h1>{{ item.title_i18n | localized: item.title }}</h1>
        <p>
          <span class="badge badge-neutral">{{ sourceKey(item.source) | t }}</span>
          <span class="badge badge-neutral">{{ kindKey(item.kind) | t }}</span>
          @if (statusKey(item.status); as key) {
            <span class="badge badge-neutral">{{ key | t }}</span>
          } @else {
            <span class="badge badge-neutral">{{ item.status }}</span>
          }
        </p>
      </header>
      <dl class="facts">
        <dt>{{ 'incident.platform' | t }}</dt>
        <dd>{{ item.platform_name }}</dd>
        <dt>{{ 'incident.impact' | t }}</dt>
        <dd>{{ impactKey(item.impact) | t }}</dd>
        <dt>{{ 'incident.started' | t }}</dt>
        <dd>{{ item.started_at | dateTime }}</dd>
        <dt>{{ 'incident.resolved' | t }}</dt>
        <dd>
          @if (item.resolved_at) {
            {{ item.resolved_at | dateTime }}
          } @else {
            <app-duration-text [incident]="item" />
          }
        </dd>
        <dt>{{ 'incident.source' | t }}</dt>
        <dd>{{ item.source_label }}</dd>
      </dl>
      @if (item.url; as url) {
        <p>
          <a [href]="url" target="_blank" rel="noopener noreferrer">{{
            'incident.openSource' | t
          }}</a>
        </p>
      }
      <section aria-labelledby="updates-heading">
        <h2 id="updates-heading">{{ 'incident.updates' | t }}</h2>
        @for (update of item.updates; track update.id) {
          <article class="update">
            <h3>{{ update.status }}</h3>
            <p class="muted">{{ update.published_at | dateTime }}</p>
            <p>{{ update.body_i18n | localized: update.body }}</p>
          </article>
        } @empty {
          <p class="muted">{{ 'incident.noUpdates' | t }}</p>
        }
      </section>
    } @else if (incident.error(); as failure) {
      <app-error-state [failure]="failure" (retry)="incident.refresh()" />
    } @else {
      <p class="muted" role="status">{{ 'common.loading' | t }}</p>
    }
  `,
  styles: `
    .page-head h1 {
      margin-bottom: 0.5rem;
    }
    .page-head p {
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
    }
    .facts {
      display: grid;
      grid-template-columns: max-content 1fr;
      gap: 0.4rem 1rem;
    }
    dt,
    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
    dd {
      margin: 0;
    }
    .update {
      padding: 0.75rem 0;
      border-top: 1px solid var(--mat-sys-outline-variant);
    }
    .update h3,
    .update p {
      margin: 0.35rem 0;
    }
  `,
})
export class IncidentDetailPage {
  readonly id = input.required<string>();
  private readonly api = inject(ObservatoryApi);

  protected readonly incident = polledResourceWith(
    () => this.id(),
    (id) => this.api.incident(Number(id)),
  );

  protected sourceKey = incidentSourceKey;
  protected kindKey = incidentKindKey;
  protected impactKey = impactKey;
  protected statusKey(status: string): TranslationKey | null {
    return incidentStatusKey(status);
  }
}
