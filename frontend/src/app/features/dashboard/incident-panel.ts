import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import type { PolledResource } from '../../core/polling/polled-resource';
import type { Page } from '../../core/models/common';
import type { IncidentOut } from '../../core/models/incidents';
import { TranslatePipe } from '../../core/i18n/translate';
import { IncidentSummary } from '../../shared/incidents/incident-summary';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';

/** Section D: the most recent incidents, active first, from official and detected sources. */
@Component({
  selector: 'app-incident-panel',
  imports: [EmptyState, ErrorState, IncidentSummary, RouterLink, TranslatePipe],
  template: `
    <section class="panel" aria-labelledby="incidents-heading">
      <header class="panel-head">
        <h2 id="incidents-heading">{{ 'dashboard.incidents' | t }}</h2>
        <a routerLink="/incidents">{{ 'dashboard.viewAll' | t }}</a>
      </header>
      @if (source().data(); as page) {
        @if (page.items.length === 0) {
          <app-empty-state message="incidents.empty" />
        } @else {
          @for (incident of page.items; track incident.id) {
            <app-incident-summary [incident]="incident" />
          }
        }
      } @else if (source().error(); as failure) {
        <app-error-state [failure]="failure" (retry)="source().refresh()" />
      } @else {
        <p class="muted">{{ 'common.loading' | t }}</p>
      }
    </section>
  `,
  styles: `
    .panel {
      display: grid;
      align-content: start;
      gap: 0.25rem;
      min-width: 0;
      padding: 1rem;
      border: 1px solid var(--mat-sys-outline-variant);
      border-radius: 14px;
      background: var(--mat-sys-surface-container-lowest);
    }

    .panel-head {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.5rem;

      h2 {
        margin: 0;
        font-size: 1.25rem;
      }
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class IncidentPanel {
  readonly source = input.required<PolledResource<Page<IncidentOut>>>();
}
