import { Component, inject } from '@angular/core';

import { ObservatoryApi } from '../../core/api/observatory-api';
import { TranslatePipe } from '../../core/i18n/translate';
import { polledResource } from '../../core/polling/polled-resource';
import { ErrorState } from '../../shared/ui/error-state';
import { FindingPanel } from './finding-panel';
import { IncidentPanel } from './incident-panel';
import { MetricsPanel } from './metrics-panel';
import { OverviewKpis } from './overview-kpis';
import { PlatformCard } from './platform-card';

/**
 * Dashboard: overview counters, one card per platform, metric charts, recent incidents and findings.
 * Every section polls on its own, so one failing request does not hide the others.
 */
@Component({
  selector: 'app-dashboard-page',
  imports: [
    ErrorState,
    FindingPanel,
    IncidentPanel,
    MetricsPanel,
    OverviewKpis,
    PlatformCard,
    TranslatePipe,
  ],
  templateUrl: './dashboard.page.html',
  styleUrl: './dashboard.page.scss',
})
export class DashboardPage {
  private readonly api = inject(ObservatoryApi);

  protected readonly overview = polledResource(() => this.api.overview());
  protected readonly platforms = polledResource(() => this.api.platforms());
  protected readonly incidents = polledResource(() =>
    this.api.incidents({
      state: 'all',
      platform_id: null,
      source: null,
      kind: null,
      limit: 20,
      offset: 0,
    }),
  );
  protected readonly findings = polledResource(() =>
    this.api.analysis({ state: 'active', platform_id: null, severity: null, limit: 5, offset: 0 }),
  );
}
