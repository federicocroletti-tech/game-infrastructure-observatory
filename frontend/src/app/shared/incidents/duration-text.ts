import { Component, computed, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DurationPipe } from '../../core/format/format.pipes';
import { TranslatePipe } from '../../core/i18n/translate';
import type { IncidentOut } from '../../core/models/incidents';
import { durationView } from './incident-timing';

/** Incident duration. Unknown when the timeline is inconsistent, so no misleading number is shown. */
@Component({
  selector: 'app-duration-text',
  imports: [DurationPipe, TranslatePipe],
  template: `
    @if (view().kind === 'unknown') {
      <span class="muted">{{ 'incidents.durationUnknown' | t }}</span>
    } @else {
      <span>{{ seconds() | duration }}</span>
      @if (view().kind === 'ongoing') {
        <span class="badge badge-neutral">{{ 'common.ongoing' | t }}</span>
      }
    }
  `,
  styles: `
    :host {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 0.4rem;
      align-items: center;
    }
  `,
})
export class DurationText {
  readonly incident = input.required<Pick<IncidentOut, 'is_active' | 'duration_seconds' | 'timeline_consistent'>>();

  protected readonly view = computed(() => durationView(this.incident()));
  protected readonly seconds = computed(() => {
    const current = this.view();
    return current.kind === 'unknown' ? null : current.seconds;
  });
}
