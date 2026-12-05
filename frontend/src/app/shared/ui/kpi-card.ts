import { Component, computed, input } from '@angular/core';

import { CountPipe } from '../../core/format/format.pipes';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';
import type { HealthStatus } from '../../core/models/common';

export type KpiTone = HealthStatus | 'stale' | 'neutral';

@Component({
  selector: 'app-kpi-card',
  imports: [CountPipe, TranslatePipe],
  template: `
    <article class="kpi" [class]="toneClass()">
      <span class="kpi-label">{{ label() | t }}</span>
      <span class="kpi-value">{{ value() | count }}</span>
    </article>
  `,
  styles: `
    .kpi {
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
      padding: 0.75rem 1rem;
      border-left: 4px solid var(--tone, var(--mat-sys-outline-variant));
      border-radius: 8px;
      background: var(--mat-sys-surface-container-low);
    }

    .kpi-label {
      color: var(--mat-sys-on-surface-variant);
      font-size: 0.85rem;
    }

    .kpi-value {
      font-size: 1.6rem;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
  `,
})
export class KpiCard {
  readonly label = input.required<TranslationKey>();
  readonly value = input<number | null>(null);
  readonly tone = input<KpiTone>('neutral');

  protected readonly toneClass = computed(() => {
    const tone = this.tone();
    if (tone === 'stale') {
      return 'tone-stale';
    }
    return tone === 'neutral' ? 'tone-neutral' : `status-${tone}`;
  });
}
