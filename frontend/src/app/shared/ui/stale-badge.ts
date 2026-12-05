import { Component } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate';

/** Marks a reading whose data is old: it is never presented as live. */
@Component({
  selector: 'app-stale-badge',
  imports: [TranslatePipe],
  template: `<span class="badge badge-stale" [attr.title]="'badge.staleHint' | t">{{
    'badge.stale' | t
  }}</span>`,
})
export class StaleBadge {}
