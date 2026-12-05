import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DateTimePipe } from '../../core/format/format.pipes';
import type { AnalysisPageOut } from '../../core/models/analysis';
import { TranslatePipe } from '../../core/i18n/translate';
import type { PolledResource } from '../../core/polling/polled-resource';
import { FindingCard } from '../../shared/analysis/finding-card';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';

/** Section E: the active correlation findings, presented as hypotheses with their confidence. */
@Component({
  selector: 'app-finding-panel',
  imports: [DateTimePipe, EmptyState, ErrorState, FindingCard, RouterLink, TranslatePipe],
  template: `
    <section class="panel" aria-labelledby="findings-heading">
      <header class="panel-head">
        <h2 id="findings-heading">{{ 'dashboard.findings' | t }}</h2>
        <a routerLink="/analysis">{{ 'dashboard.viewAll' | t }}</a>
      </header>
      <p class="muted small">{{ 'dashboard.findingsHint' | t }}</p>
      @if (source().data(); as page) {
        @if (page.items.length === 0) {
          <app-empty-state message="analysis.empty" />
        } @else {
          @for (finding of page.items; track finding.id) {
            <app-finding-card [finding]="finding" />
          }
        }
        <p class="muted small">
          {{ 'analysis.lastRun' | t }}:
          @if (page.last_run_at; as lastRun) {
            {{ lastRun | dateTime }}
          } @else {
            {{ 'analysis.neverRun' | t }}
          }
        </p>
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
      gap: 0.6rem;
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

    .small {
      margin: 0;
      font-size: 0.8rem;
    }
  `,
})
export class FindingPanel {
  readonly source = input.required<PolledResource<AnalysisPageOut>>();
}
