import { Component, computed, input } from '@angular/core';

import { DateTimePipe } from '../../core/format/format.pipes';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';
import type { OverviewOut } from '../../core/models/status';
import { STATUS_ORDER, statusKey } from '../../core/status/status-presentation';
import { KpiCard, KpiTone } from '../../shared/ui/kpi-card';

interface KpiItem {
  readonly label: TranslationKey;
  readonly count: number;
  readonly tone: KpiTone;
}

/** Section A of the dashboard: status counts first, then the activity counters. */
@Component({
  selector: 'app-overview-kpis',
  imports: [DateTimePipe, KpiCard, TranslatePipe],
  template: `
    <div class="kpi-grid">
      @for (item of statusItems(); track item.label) {
        <app-kpi-card [label]="item.label" [value]="item.count" [tone]="item.tone" />
      }
    </div>
    <div class="kpi-grid">
      @for (item of activityItems(); track item.label) {
        <app-kpi-card [label]="item.label" [value]="item.count" [tone]="item.tone" />
      }
    </div>
    <p class="muted small">
      {{ 'dashboard.kpi.generatedAt' | t }}: {{ overview().generated_at | dateTime }}
    </p>
  `,
  styles: `
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 0.75rem;
      margin-bottom: 0.75rem;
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
export class OverviewKpis {
  readonly overview = input.required<OverviewOut>();

  protected readonly statusItems = computed<KpiItem[]>(() => {
    const services = this.overview().services;
    const statuses: KpiItem[] = STATUS_ORDER.map((status) => ({
      label: statusKey(status),
      count: services[status],
      tone: status,
    }));
    return [...statuses, { label: 'badge.stale', count: services.stale, tone: 'stale' }];
  });

  protected readonly activityItems = computed<KpiItem[]>(() => [
    { label: 'dashboard.kpi.platforms', count: this.overview().platforms_monitored, tone: 'neutral' },
    { label: 'dashboard.kpi.activeIncidents', count: this.overview().active_incidents, tone: 'neutral' },
    { label: 'dashboard.kpi.upcoming', count: this.overview().upcoming_maintenances, tone: 'neutral' },
    { label: 'dashboard.kpi.findings', count: this.overview().active_findings, tone: 'neutral' },
    { label: 'dashboard.kpi.components', count: this.overview().services.total, tone: 'neutral' },
  ]);
}
