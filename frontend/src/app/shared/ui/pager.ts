import { Component, computed, input, output } from '@angular/core';
import { MatButton } from '@angular/material/button';

import { TranslatePipe } from '../../core/i18n/translate';
import { pageInfo } from './page-info';

@Component({
  selector: 'app-pager',
  imports: [MatButton, TranslatePipe],
  template: `
    <nav class="pager" [attr.aria-label]="'common.pagination' | t">
      <button
        mat-stroked-button
        type="button"
        [disabled]="!info().hasPrevious"
        (click)="move(-1)"
      >
        {{ 'common.previous' | t }}
      </button>
      <span class="muted">{{ 'common.showing' | t: range() }}</span>
      <button mat-stroked-button type="button" [disabled]="!info().hasNext" (click)="move(1)">
        {{ 'common.next' | t }}
      </button>
    </nav>
  `,
  styles: `
    .pager {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: center;
      gap: 0.75rem;
      margin-top: 0.75rem;
    }
  `,
})
export class Pager {
  readonly total = input.required<number>();
  readonly limit = input.required<number>();
  readonly offset = input.required<number>();
  readonly offsetChange = output<number>();

  protected readonly info = computed(() => pageInfo(this.total(), this.limit(), this.offset()));
  protected readonly range = computed(() => ({
    from: this.info().from,
    to: this.info().to,
    total: this.total(),
  }));

  protected move(direction: 1 | -1): void {
    this.offsetChange.emit(Math.max(0, this.offset() + direction * this.limit()));
  }
}
