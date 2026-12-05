import { Component, input } from '@angular/core';
import type { EChartsCoreOption } from 'echarts/core';

import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';
import { EChart } from './echart';
import { EmptyState } from './empty-state';

/** A titled chart, or an empty state when the selected range has no series. */
@Component({
  selector: 'app-chart-card',
  imports: [EChart, EmptyState, TranslatePipe],
  template: `
    <figure class="chart-card">
      <figcaption>{{ title() | t }}</figcaption>
      @if (option(); as chart) {
        <app-echart [option]="chart" [label]="title() | t" />
      } @else {
        <app-empty-state message="metrics.noSeries" />
      }
    </figure>
  `,
  styles: `
    .chart-card {
      margin: 0;
      min-width: 0;
      padding: 0.75rem;
      border: 1px solid var(--mat-sys-outline-variant);
      border-radius: 12px;
    }

    figcaption {
      margin-bottom: 0.5rem;
      font-weight: 500;
    }
  `,
})
export class ChartCard {
  readonly title = input.required<TranslationKey>();
  readonly option = input<EChartsCoreOption | null>(null);
}
