import { Component, computed, inject } from '@angular/core';

import { ConnectionStatus } from '../../core/connection/connection-status';
import { bannerView } from '../../core/connection/banner-view';
import { TranslatePipe } from '../../core/i18n/translate';
import { LanguageService } from '../../core/i18n/language';

/** Shown while the backend cannot be reached or the database is down. Hidden when data flows. */
@Component({
  selector: 'app-connection-banner',
  imports: [TranslatePipe],
  template: `
    @if (view(); as banner) {
      <section class="connection-banner" role="alert">
        <strong>{{ banner.titleKey | t: banner.params }}</strong>
        <span>{{ banner.detailKey | t: banner.params }}</span>
        @if (banner.requestId; as requestId) {
          <span class="request-id">{{ 'banner.requestId' | t: { id: requestId } }}</span>
        }
      </section>
    }
  `,
  styles: `
    .connection-banner {
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem 1rem;
      align-items: baseline;
      padding: 0.6rem 1.25rem;
      background: color-mix(in srgb, var(--status-major_outage) 14%, white);
      border-bottom: 2px solid var(--status-major_outage);
    }

    .request-id {
      color: var(--mat-sys-on-surface-variant);
      font-size: 0.8rem;
    }
  `,
})
export class ConnectionBanner {
  private readonly connection = inject(ConnectionStatus);
  private readonly languages = inject(LanguageService);

  protected readonly view = computed(() =>
    bannerView(this.connection.issue(), this.languages.locale()),
  );
}
