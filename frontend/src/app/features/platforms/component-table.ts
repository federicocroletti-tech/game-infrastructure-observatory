import { Component, input, signal } from '@angular/core';
import { MatButton } from '@angular/material/button';

import { MillisecondsPipe } from '../../core/format/format.pipes';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { CheckOutcome, ComponentCategory } from '../../core/models/common';
import type { ComponentOut } from '../../core/models/status';
import { categoryKey, outcomeKey } from '../../core/status/status-presentation';
import { ReadingStatus } from '../../shared/ui/reading-status';
import { CheckDrilldown } from './check-drilldown';

/** Components and synthetic checks of one page. A synthetic check expands into its per-probe view. */
@Component({
  selector: 'app-component-table',
  imports: [
    CheckDrilldown,
    LocalizedPipe,
    MatButton,
    MillisecondsPipe,
    ReadingStatus,
    TranslatePipe,
  ],
  template: `
    <div class="table-wrap">
      <table class="components">
        <thead>
          <tr>
            <th scope="col">{{ 'platform.col.name' | t }}</th>
            <th scope="col">{{ 'platform.col.category' | t }}</th>
            <th scope="col">{{ 'platform.col.source' | t }}</th>
            <th scope="col">{{ 'platform.col.status' | t }}</th>
            <th scope="col">{{ 'platform.col.outcome' | t }}</th>
            <th scope="col">{{ 'platform.col.http' | t }}</th>
            <th scope="col">{{ 'platform.col.latency' | t }}</th>
            <th scope="col"><span class="visually-hidden">{{ 'common.details' | t }}</span></th>
          </tr>
        </thead>
        <tbody>
          @for (item of items(); track item.id) {
            <tr>
              <td>
                <span>{{ item.name_i18n | localized: item.name }}</span>
                @if (item.verifies; as verifies) {
                  <span class="muted small">{{ verifies | localized }}</span>
                }
              </td>
              <td>{{ categoryLabel(item.category) | t }}</td>
              <td>{{ sourceLabel(item) | t }}</td>
              <td>
                <app-reading-status [reading]="item.reading" />
              </td>
              <td>
                @if (item.inconclusive_reason; as reason) {
                  <span class="badge badge-inconclusive">{{ 'common.inconclusive' | t }}</span>
                  <span class="small">{{ outcomeLabel(reason) | t }}</span>
                } @else if (item.last_outcome; as outcome) {
                  <span>{{ outcomeLabel(outcome) | t }}</span>
                } @else if (item.status_raw) {
                  <span class="muted small">{{ item.status_raw }}</span>
                } @else {
                  <span class="muted">{{ 'common.notAvailable' | t }}</span>
                }
              </td>
              <td>{{ item.last_http_status ?? ('common.notAvailable' | t) }}</td>
              <td>{{ item.last_total_ms | milliseconds }}</td>
              <td>
                @if (item.source === 'synthetic') {
                  <button
                    mat-button
                    type="button"
                    [attr.aria-expanded]="expandedId() === item.id"
                    (click)="toggle(item.id)"
                  >
                    {{ 'common.details' | t }}
                  </button>
                }
              </td>
            </tr>
            @if (expandedId() === item.id) {
              <tr class="drilldown-row">
                <td colspan="8">
                  <app-check-drilldown [component]="item" />
                </td>
              </tr>
            }
          } @empty {
            <tr>
              <td colspan="8" class="muted">{{ 'platform.noComponents' | t }}</td>
            </tr>
          }
        </tbody>
      </table>
    </div>
  `,
  styles: `
    .table-wrap {
      overflow-x: auto;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }

    th,
    td {
      padding: 0.5rem 0.6rem;
      border-bottom: 1px solid var(--mat-sys-outline-variant);
      text-align: left;
      vertical-align: top;
    }

    th {
      color: var(--mat-sys-on-surface-variant);
      font-weight: 500;
    }

    td > span {
      display: block;
    }

    .drilldown-row td {
      background: var(--mat-sys-surface-container-low);
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }

    .small {
      font-size: 0.8rem;
    }
  `,
})
export class ComponentTable {
  readonly items = input.required<readonly ComponentOut[]>();

  protected readonly expandedId = signal<number | null>(null);

  protected toggle(id: number): void {
    this.expandedId.update((current) => (current === id ? null : id));
  }

  protected categoryLabel(category: ComponentCategory): TranslationKey {
    return categoryKey(category);
  }

  protected sourceLabel(item: ComponentOut): TranslationKey {
    return item.source === 'official' ? 'componentSource.official' : 'componentSource.synthetic';
  }

  protected outcomeLabel(outcome: CheckOutcome): TranslationKey {
    return outcomeKey(outcome);
  }
}
