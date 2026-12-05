import { Component, inject, signal } from '@angular/core';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { TranslatePipe } from '../../core/i18n/translate';
import { polledResourceWith } from '../../core/polling/polled-resource';
import { IncidentSummary } from '../../shared/incidents/incident-summary';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';
import { Pager } from '../../shared/ui/pager';

const PAGE_SIZE = 25;

@Component({
  selector: 'app-incidents-page',
  imports: [EmptyState, ErrorState, IncidentSummary, Pager, TranslatePipe],
  template: `
    <header class="page-head">
      <h1>{{ 'incidents.title' | t }}</h1>
      <p class="muted">{{ 'incidents.intro' | t }}</p>
    </header>
    @if (incidents.data(); as page) {
      @for (incident of page.items; track incident.id) {
        <app-incident-summary [incident]="incident" />
      } @empty {
        <app-empty-state message="incidents.empty" />
      }
      <app-pager
        [total]="page.total"
        [limit]="page.limit"
        [offset]="page.offset"
        (offsetChange)="offset.set($event)"
      />
    } @else if (incidents.error(); as failure) {
      <app-error-state [failure]="failure" (retry)="incidents.refresh()" />
    } @else {
      <p class="muted" role="status">{{ 'common.loading' | t }}</p>
    }
  `,
  styles: `
    .page-head {
      margin-bottom: 1.25rem;
    }
    .page-head h1 {
      margin-bottom: 0.4rem;
    }
    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class IncidentsPage {
  private readonly api = inject(ObservatoryApi);
  protected readonly offset = signal(0);

  protected readonly incidents = polledResourceWith(
    () => this.offset(),
    (offset) =>
      this.api.incidents({
        state: 'all',
        platform_id: null,
        source: null,
        kind: null,
        limit: PAGE_SIZE,
        offset,
      }),
  );
}
