import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { MatButtonToggle, MatButtonToggleChange, MatButtonToggleGroup } from '@angular/material/button-toggle';
import { MatToolbar } from '@angular/material/toolbar';
import { RouterLink, RouterLinkActive } from '@angular/router';

import { ConnectionStatus } from '../core/connection/connection-status';
import type { TranslationKey } from '../core/i18n/dictionary';
import { LANGUAGES, Language, LanguageService } from '../core/i18n/language';
import { TranslatePipe } from '../core/i18n/translate';
import { ClockTimePipe } from '../core/format/format.pipes';
import { optionalOneOf } from '../shared/ui/option-values';

interface NavItem {
  readonly path: string;
  readonly label: TranslationKey;
  readonly exact: boolean;
}

const NAV_ITEMS: readonly NavItem[] = [
  { path: '/', label: 'nav.dashboard', exact: true },
  { path: '/incidents', label: 'nav.incidents', exact: false },
  { path: '/analysis', label: 'nav.analysis', exact: false },
  { path: '/sources', label: 'nav.sources', exact: false },
];

@Component({
  selector: 'app-site-header',
  imports: [
    ClockTimePipe,
    MatButtonToggle,
    MatButtonToggleGroup,
    MatToolbar,
    RouterLink,
    RouterLinkActive,
    TranslatePipe,
  ],
  templateUrl: './site-header.html',
  styleUrl: './site-header.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SiteHeader {
  protected readonly languages = inject(LanguageService);
  protected readonly connection = inject(ConnectionStatus);
  protected readonly navItems = NAV_ITEMS;
  protected readonly languageChoices: readonly { readonly value: Language; readonly label: TranslationKey }[] = [
    { value: 'en', label: 'lang.en' },
    { value: 'it', label: 'lang.it' },
  ];
  protected readonly exactMatch = { exact: true };
  protected readonly partialMatch = { exact: false };

  protected setLanguage(event: MatButtonToggleChange): void {
    const language = optionalOneOf(LANGUAGES, event.value);
    if (language !== null) {
      this.languages.set(language);
    }
  }
}
