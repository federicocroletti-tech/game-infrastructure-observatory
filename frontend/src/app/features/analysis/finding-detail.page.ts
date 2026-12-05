import { Component, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { TranslatePipe } from '../../core/i18n/translate';
import { polledResourceWith } from '../../core/polling/polled-resource';
import { FindingCard } from '../../shared/analysis/finding-card';
import { ErrorState } from '../../shared/ui/error-state';

@Component({
  selector: 'app-finding-detail-page',
  imports: [ErrorState, FindingCard, RouterLink, TranslatePipe],
  template: `
    <p>
      <a routerLink="/analysis">{{ 'analysis.title' | t }}</a>
    </p>
    @if (finding.data(); as item) {
      <app-finding-card [finding]="item" [detailed]="true" />
    } @else if (finding.error(); as failure) {
      <app-error-state [failure]="failure" (retry)="finding.refresh()" />
    } @else {
      <p class="muted" role="status">{{ 'common.loading' | t }}</p>
    }
  `,
  styles: `
    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class FindingDetailPage {
  readonly id = input.required<string>();
  private readonly api = inject(ObservatoryApi);

  protected readonly finding = polledResourceWith(
    () => this.id(),
    (id) => this.api.finding(Number(id)),
  );
}
