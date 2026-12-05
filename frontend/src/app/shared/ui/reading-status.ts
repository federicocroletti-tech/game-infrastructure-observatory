import { Component, computed, input } from '@angular/core';

import { AgePipe } from '../../core/format/format.pipes';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';
import type { StatusReadingOut } from '../../core/models/common';
import { viewOfReading } from '../../core/status/status-presentation';
import { StaleBadge } from './stale-badge';
import { StatusBadge } from './status-badge';

/**
 * A status with its freshness: the badge, the Stale marker and how long ago the value was confirmed.
 * `noneLabel` explains a missing reading (for example a platform with no official source).
 */
@Component({
  selector: 'app-reading-status',
  imports: [StatusBadge, StaleBadge, AgePipe, TranslatePipe],
  template: `
    <span class="reading">
      <app-status-badge [status]="view().status" />
      @if (view().stale) {
        <app-stale-badge />
      }
      @if (ageKey(); as key) {
        <span class="muted">{{ key | t }} {{ view().ageSeconds | age }}</span>
      } @else {
        <span class="muted">{{ noneLabel() | t }}</span>
      }
    </span>
  `,
  styles: `
    .reading {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.4rem;
    }
  `,
})
export class ReadingStatus {
  readonly reading = input<StatusReadingOut | null | undefined>(null);
  readonly noneLabel = input<TranslationKey>('freshness.unavailable');

  protected readonly view = computed(() => viewOfReading(this.reading()));
  protected readonly ageKey = computed<TranslationKey | null>(() => {
    const current = this.view();
    if (current.freshness === 'unavailable' || current.ageSeconds === null) {
      return null;
    }
    return current.stale ? 'reading.lastConfirmed' : 'reading.confirmed';
  });
}
