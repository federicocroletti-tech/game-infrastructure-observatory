import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { CountPipe } from '../../core/format/format.pipes';
import { TranslatePipe } from '../../core/i18n/translate';
import type { PlatformOut } from '../../core/models/status';
import { CategoryRow } from '../../shared/status/category-row';
import { ReadingStatus } from '../../shared/ui/reading-status';

/** Section B: one card per platform with its headline status, both sources and its categories. */
@Component({
  selector: 'app-platform-card',
  imports: [CategoryRow, CountPipe, ReadingStatus, RouterLink, TranslatePipe],
  template: `
    <article class="platform-card">
      <header class="card-head">
        <div>
          <h3><a [routerLink]="['/platforms', platform().id]">{{ platform().name }}</a></h3>
          <p class="muted small">{{ platform().vendor }}</p>
        </div>
        <app-reading-status [reading]="platform().effective" />
      </header>
      <div class="sources">
        <div class="source-line">
          <span class="source-label">{{ 'common.official' | t }}</span>
          <app-reading-status [reading]="platform().official" [noneLabel]="'reading.noSource'" />
        </div>
        <div class="source-line">
          <span class="source-label">{{ 'common.observed' | t }}</span>
          <app-reading-status
            [reading]="platform().observed"
            [noneLabel]="'reading.noObservations'"
          />
        </div>
      </div>
      @if (platform().official_description; as description) {
        <p class="muted small">{{ description }}</p>
      }
      <div class="categories">
        @for (category of platform().categories; track category.category) {
          <app-category-row [category]="category" />
        }
      </div>
      <footer class="counts muted small">
        <span>{{ 'common.components' | t }}: {{ platform().component_counts.total | count }}</span>
        <span>{{ 'dashboard.kpi.activeIncidents' | t }}: {{ platform().active_incidents | count }}</span>
        <span>
          {{ 'dashboard.kpi.upcoming' | t }}: {{ platform().upcoming_maintenances | count }}
        </span>
      </footer>
      @if (platform().source.last_poll_error; as error) {
        <p class="poll-error small">{{ 'source.lastError' | t }}: {{ error }}</p>
      }
    </article>
  `,
  styles: `
    :host {
      display: block;
      min-width: 0;
    }

    .platform-card {
      display: grid;
      gap: 0.6rem;
      height: 100%;
      box-sizing: border-box;
      padding: 1rem;
      border: 1px solid var(--mat-sys-outline-variant);
      border-radius: 14px;
      background: var(--mat-sys-surface-container-lowest);
    }

    .card-head {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.5rem;

      h3 {
        margin: 0;
        font-size: 1.15rem;
      }
    }

    .sources {
      display: grid;
      gap: 0.35rem;
    }

    .source-line {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.5rem;
    }

    .source-label {
      min-width: 5.5rem;
      color: var(--mat-sys-on-surface-variant);
      font-size: 0.85rem;
    }

    .counts {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }

    .small {
      margin: 0;
      font-size: 0.8rem;
    }

    .poll-error {
      margin: 0;
      color: var(--status-major_outage);
    }
  `,
})
export class PlatformCard {
  readonly platform = input.required<PlatformOut>();
}
