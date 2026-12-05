import { Pipe, PipeTransform, inject } from '@angular/core';

import type { LocalizedText } from '../models/common';
import { TranslationKey } from './dictionary';
import { Language, LanguageService } from './language';
import { Translator } from './translator';
import { TranslationParams } from './translation';

/** Translates a typed key into the current language. Impure, so a language switch re-renders. */
@Pipe({ name: 't', pure: false })
export class TranslatePipe implements PipeTransform {
  private readonly translator = inject(Translator);

  transform(key: TranslationKey, params?: TranslationParams): string {
    return this.translator.t(key, params);
  }
}

/** The text in `language`, falling back to English when the requested one is empty. */
export function pickLocalized(
  text: LocalizedText | null | undefined,
  language: Language,
  fallback = '',
): string {
  if (!text) {
    return fallback;
  }
  return text[language] || text.en || fallback;
}

/** Renders a backend `{en, it}` text in the current language. */
@Pipe({ name: 'localized', pure: false })
export class LocalizedPipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(text: LocalizedText | null | undefined, fallback = ''): string {
    return pickLocalized(text, this.languages.language(), fallback);
  }
}
