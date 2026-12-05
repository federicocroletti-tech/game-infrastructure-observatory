import { Component, computed, input, output } from '@angular/core';
import { MatButton } from '@angular/material/button';

import type { ApiFailure } from '../../core/api/api-failure';
import { failureMessage } from '../../core/api/failure-message';
import { TranslatePipe } from '../../core/i18n/translate';

@Component({
  selector: 'app-error-state',
  imports: [MatButton, TranslatePipe],
  template: `
    <div class="error-state" role="alert">
      <p class="message">{{ message().key | t: message().params }}</p>
      @if (failure().requestId; as requestId) {
        <p class="muted small">{{ 'common.requestId' | t }}: {{ requestId }}</p>
      }
      <button mat-stroked-button type="button" (click)="retry.emit()">
        {{ 'common.retry' | t }}
      </button>
    </div>
  `,
  styles: `
    .error-state {
      display: grid;
      justify-items: start;
      gap: 0.5rem;
      padding: 1rem;
      border-left: 4px solid var(--status-major_outage);
      border-radius: 8px;
      background: var(--mat-sys-surface-container-low);
    }

    .message {
      margin: 0;
      font-weight: 500;
    }

    .small {
      font-size: 0.85rem;
    }
  `,
})
export class ErrorState {
  readonly failure = input.required<ApiFailure>();
  readonly retry = output<void>();

  protected readonly message = computed(() => failureMessage(this.failure()));
}
