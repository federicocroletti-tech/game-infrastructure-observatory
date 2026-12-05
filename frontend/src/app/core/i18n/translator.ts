import { Injectable, inject } from '@angular/core';

import { DICTIONARIES, TranslationKey } from './dictionary';
import { LanguageService } from './language';
import { TranslationParams, translateWith } from './translation';

/** Translation for TypeScript code (chart labels, titles). Reads the language signal, so it is reactive. */
@Injectable({ providedIn: 'root' })
export class Translator {
  private readonly languages = inject(LanguageService);

  t(key: TranslationKey, params?: TranslationParams): string {
    return translateWith(DICTIONARIES, this.languages.language(), key, params);
  }
}
