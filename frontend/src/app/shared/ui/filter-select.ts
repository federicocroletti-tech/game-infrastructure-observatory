import { Component, computed, input, output } from '@angular/core';
import { MatFormField, MatLabel } from '@angular/material/form-field';
import { MatOption, MatSelect } from '@angular/material/select';

import type { TranslationKey } from '../../core/i18n/dictionary';
import { TranslatePipe } from '../../core/i18n/translate';
import { optionalOneOf } from './option-values';

export interface FilterOption {
  readonly value: string;
  /** Already translated, or a proper name such as a platform. */
  readonly label: string;
}

/** A select for a filter. With `includeAll`, the first choice ("All") emits null. */
@Component({
  selector: 'app-filter-select',
  imports: [MatFormField, MatLabel, MatSelect, MatOption, TranslatePipe],
  template: `
    <mat-form-field appearance="outline" subscriptSizing="dynamic">
      <mat-label>{{ label() | t }}</mat-label>
      <mat-select [value]="value()" (selectionChange)="select($event.value)">
        @if (includeAll()) {
          <mat-option [value]="null">{{ 'common.all' | t }}</mat-option>
        }
        @for (option of options(); track option.value) {
          <mat-option [value]="option.value">{{ option.label }}</mat-option>
        }
      </mat-select>
    </mat-form-field>
  `,
})
export class FilterSelect {
  readonly label = input.required<TranslationKey>();
  readonly options = input.required<readonly FilterOption[]>();
  readonly value = input<string | null>(null);
  readonly includeAll = input(true);
  readonly valueChange = output<string | null>();

  private readonly values = computed(() => this.options().map((option) => option.value));

  protected select(value: unknown): void {
    this.valueChange.emit(optionalOneOf(this.values(), value));
  }
}
