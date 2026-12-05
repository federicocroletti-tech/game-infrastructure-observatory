import { Component, computed, input } from '@angular/core';

import { CountPipe } from '../../core/format/format.pipes';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { CategoryOut } from '../../core/models/status';
import { categoryKey } from '../../core/status/status-presentation';
import { ReadingStatus } from '../ui/reading-status';

/** One category of a platform: headline status, official and observed sides, and divergence. */
@Component({
  selector: 'app-category-row',
  imports: [CountPipe, LocalizedPipe, ReadingStatus, TranslatePipe],
  template: `
    <div class="category-row" [class.divergent]="category().divergent">
      <div class="category-head">
        <strong>{{ nameKey() | t }}</strong>
        <app-reading-status [reading]="category().effective" />
        @if (category().divergent) {
          <span class="badge badge-divergent" [attr.title]="'common.divergentHint' | t">
            {{ 'common.divergent' | t }}
          </span>
        }
      </div>
      <div class="category-sources">
        <span class="source-label">{{ 'common.official' | t }}</span>
        <app-reading-status [reading]="category().official" [noneLabel]="'reading.noSource'" />
        <span class="source-label">{{ 'common.observed' | t }}</span>
        <app-reading-status [reading]="category().observed" [noneLabel]="'reading.noObservations'" />
      </div>
      <p class="muted small">
        {{ 'common.officialComponents' | t }}: {{ category().official_components | count }} ·
        {{ 'common.checks' | t }}: {{ category().synthetic_checks | count }}
      </p>
      @if (category().note; as note) {
        <p class="note small">{{ note | localized }}</p>
      }
    </div>
  `,
  styles: `
    .category-row {
      display: grid;
      gap: 0.35rem;
      padding: 0.6rem 0;
      border-top: 1px solid var(--mat-sys-outline-variant);
    }

    .category-head,
    .category-sources {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.4rem 0.6rem;
    }

    .category-head strong {
      min-width: 6.5rem;
    }

    .source-label {
      color: var(--mat-sys-on-surface-variant);
      font-size: 0.8rem;
    }

    .note {
      margin: 0;
      font-style: italic;
    }

    .small {
      margin: 0;
      font-size: 0.8rem;
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class CategoryRow {
  readonly category = input.required<CategoryOut>();

  protected readonly nameKey = computed(() => categoryKey(this.category().category));
}
