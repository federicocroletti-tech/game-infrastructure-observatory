import { Component, computed, input } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate';
import type { HealthStatus } from '../../core/models/common';
import { statusKey } from '../../core/status/status-presentation';

/** Operational, degraded, outage, maintenance or unknown. Unknown is grey and never green. */
@Component({
  selector: 'app-status-badge',
  imports: [TranslatePipe],
  template: `<span class="badge" [class]="toneClass()">{{ labelKey() | t }}</span>`,
})
export class StatusBadge {
  readonly status = input.required<HealthStatus>();

  protected readonly labelKey = computed(() => statusKey(this.status()));
  protected readonly toneClass = computed(() => `status-${this.status()}`);
}
