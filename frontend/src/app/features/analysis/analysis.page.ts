import { Component, inject, signal } from '@angular/core';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { TranslatePipe } from '../../core/i18n/translate';
import { polledResourceWith } from '../../core/polling/polled-resource';
import { FindingCard } from '../../shared/analysis/finding-card';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';
import { Pager } from '../../shared/ui/pager';

const PAGE_SIZE = 20;

@Component({
  selector: 'app-analysis-page',
  imports: [EmptyState, ErrorState, FindingCard, Pager, TranslatePipe],
  template: `
    <header class="page-head">
      <h1>{{ 'analysis.title' | t }}</h1>
      <p class="muted">{{ 'analysis.intro' | t }}</p>
    </header>
    @if (findings.data(); as page) {
      @for (finding of page.items; track finding.id) {
        <app-finding-card [finding]="finding" />
      } @empty {
        <app-empty-state message="analysis.empty" />
      }
      <app-pager
        [total]="page.total"
        [limit]="page.limit"
        [offset]="page.offset"
        (offsetChange)="offset.set($event)"
      />
      <p class="muted small">
        {{ 'analysis.lastRun' | t }}:
        @if (page.last_run_at) {
          {{ page.last_run_at }}
        } @else {
          {{ 'analysis.neverRun' | t }}
        }
      </p>
    } @else if (findings.error(); as failure) {
      <app-error-state [failure]="failure" (retry)="findings.refresh()" />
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
    .small {
      font-size: 0.85rem;
    }
  `,
})
export class AnalysisPage {
  private readonly api = inject(ObservatoryApi);
  protected readonly offset = signal(0);

  protected readonly findings = polledResourceWith(
    () => this.offset(),
    (offset) =>
      this.api.analysis({
        state: 'all',
        platform_id: null,
        severity: null,
        limit: PAGE_SIZE,
        offset,
      }),
  );
}
