import { Component, input } from '@angular/core';

import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';

@Component({
  selector: 'app-empty-state',
  imports: [TranslatePipe],
  template: `<p class="empty-state">{{ message() | t }}</p>`,
  styles: `
    .empty-state {
      margin: 0;
      padding: 1rem;
      color: var(--mat-sys-on-surface-variant);
      text-align: center;
    }
  `,
})
export class EmptyState {
  readonly message = input<TranslationKey>('common.emptyList');
}
