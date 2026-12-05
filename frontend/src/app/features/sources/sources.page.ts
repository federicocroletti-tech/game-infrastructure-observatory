import { Component, inject } from '@angular/core';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { TranslatePipe } from '../../core/i18n/translate';
import { polledResource } from '../../core/polling/polled-resource';
import { SourceInfo } from '../../shared/status/source-info';
import { EmptyState } from '../../shared/ui/empty-state';
import { ErrorState } from '../../shared/ui/error-state';

@Component({
  selector: 'app-sources-page',
  imports: [EmptyState, ErrorState, SourceInfo, TranslatePipe],
  template: `
    <header class="page-head">
      <h1>{{ 'sources.title' | t }}</h1>
      <p class="muted">{{ 'sources.intro' | t }}</p>
    </header>
    @if (platforms.data(); as items) {
      @for (platform of items; track platform.id) {
        <section class="source-card" [attr.aria-labelledby]="'source-' + platform.id">
          <h2 [id]="'source-' + platform.id">{{ platform.name }}</h2>
          <app-source-info [platform]="platform" />
        </section>
      } @empty {
        <app-empty-state message="sources.empty" />
      }
      <p class="muted">{{ 'sources.explanation' | t }}</p>
    } @else if (platforms.error(); as failure) {
      <app-error-state [failure]="failure" (retry)="platforms.refresh()" />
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
    .source-card {
      margin-bottom: 1rem;
      padding: 1rem;
      border: 1px solid var(--mat-sys-outline-variant);
      border-radius: 14px;
    }
    .source-card h2 {
      margin-top: 0;
    }
    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class SourcesPage {
  private readonly api = inject(ObservatoryApi);
  protected readonly platforms = polledResource(() => this.api.platforms());
}
