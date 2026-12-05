import { Component, input } from '@angular/core';

import { DateTimePipe } from '../../core/format/format.pipes';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { TranslationKey } from '../../core/i18n/dictionary';
import type { CheckOutcome } from '../../core/models/common';
import type { ComponentOut } from '../../core/models/status';
import { outcomeKey } from '../../core/status/status-presentation';
import { StatusBadge } from '../../shared/ui/status-badge';

/**
 * Drill-down of one synthetic check: what it verifies, its limits, and each probe's observation with
 * the region it ran from. Regions appear only where a probe actually measured.
 */
@Component({
  selector: 'app-check-drilldown',
  imports: [DateTimePipe, LocalizedPipe, StatusBadge, TranslatePipe],
  template: `
    <div class="drilldown">
      <dl class="facts">
        <dt>{{ 'platform.drill.target' | t }}</dt>
        <dd>{{ component().target ?? ('common.notAvailable' | t) }}</dd>
        <dt>{{ 'platform.drill.limitations' | t }}</dt>
        <dd>
          @if (component().limitations.length > 0) {
            <ul>
              @for (item of component().limitations; track $index) {
                <li>{{ item | localized }}</li>
              }
            </ul>
          } @else {
            {{ 'common.none' | t }}
          }
        </dd>
        <dt>{{ 'platform.drill.lastError' | t }}</dt>
        <dd>{{ component().last_error ?? ('common.none' | t) }}</dd>
      </dl>
      @if (component().inconclusive_reason) {
        <p class="note">{{ 'platform.drill.inconclusiveNote' | t }}</p>
      }
      <h4>{{ 'platform.drill.observations' | t }}</h4>
      @if (component().observations.length > 0) {
        <table>
          <thead>
            <tr>
              <th scope="col">{{ 'platform.drill.col.probe' | t }}</th>
              <th scope="col">{{ 'platform.drill.col.region' | t }}</th>
              <th scope="col">{{ 'platform.drill.col.status' | t }}</th>
              <th scope="col">{{ 'platform.drill.col.measured' | t }}</th>
              <th scope="col">{{ 'platform.drill.col.outcome' | t }}</th>
            </tr>
          </thead>
          <tbody>
            @for (observation of component().observations; track observation.probe_id) {
              <tr>
                <td>{{ observation.probe_id }}</td>
                <td>{{ observation.region_id }}</td>
                <td><app-status-badge [status]="observation.status" /></td>
                <td>{{ observation.last_measured_at | dateTime }}</td>
                <td>
                  @if (observation.last_outcome; as outcome) {
                    {{ outcomeLabel(outcome) | t }}
                  } @else {
                    {{ 'common.notAvailable' | t }}
                  }
                </td>
              </tr>
            }
          </tbody>
        </table>
      } @else {
        <p class="muted">{{ 'platform.drill.noObservations' | t }}</p>
      }
    </div>
  `,
  styles: `
    .facts {
      display: grid;
      grid-template-columns: max-content 1fr;
      gap: 0.35rem 1rem;
      margin: 0;
    }

    dt {
      color: var(--mat-sys-on-surface-variant);
    }

    dd {
      margin: 0;
      overflow-wrap: anywhere;
    }

    ul {
      margin: 0;
      padding-left: 1.1rem;
    }

    h4 {
      margin: 0.75rem 0 0.25rem;
    }

    table {
      width: 100%;
      border-collapse: collapse;
    }

    th,
    td {
      padding: 0.3rem 0.5rem;
      text-align: left;
      border-bottom: 1px solid var(--mat-sys-outline-variant);
    }

    .note {
      margin: 0.5rem 0 0;
      font-style: italic;
    }

    .muted {
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class CheckDrilldown {
  readonly component = input.required<ComponentOut>();

  protected outcomeLabel(outcome: CheckOutcome): TranslationKey {
    return outcomeKey(outcome);
  }
}
