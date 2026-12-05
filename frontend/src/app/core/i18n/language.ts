import { DOCUMENT } from '@angular/common';
import { Injectable, computed, effect, inject, signal } from '@angular/core';

export const LANGUAGES = ['en', 'it'] as const;
export type Language = (typeof LANGUAGES)[number];

export const LANGUAGE_STORAGE_KEY = 'observatory.language';

export function isLanguage(value: unknown): value is Language {
  return typeof value === 'string' && (LANGUAGES as readonly string[]).includes(value);
}

/** Stored choice first, then the browser language (Italian when it starts with "it"), then English. */
export function resolveLanguage(stored: string | null, browserLanguage: string): Language {
  if (isLanguage(stored)) {
    return stored;
  }
  return browserLanguage.toLowerCase().startsWith('it') ? 'it' : 'en';
}

/** BCP 47 locale used for dates, durations and numbers. */
export function localeOf(language: Language): string {
  return language === 'it' ? 'it-IT' : 'en-GB';
}

@Injectable({ providedIn: 'root' })
export class LanguageService {
  private readonly document = inject(DOCUMENT);

  readonly language = signal<Language>(
    resolveLanguage(readStoredLanguage(), this.document.defaultView?.navigator.language ?? 'en'),
  );
  readonly locale = computed(() => localeOf(this.language()));

  constructor() {
    effect(() => {
      this.document.documentElement.lang = this.language();
    });
  }

  set(language: Language): void {
    this.language.set(language);
    writeStoredLanguage(language);
  }
}

function readStoredLanguage(): string | null {
  try {
    return window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
  } catch {
    // Storage can be blocked by privacy settings; the browser language is used instead.
    return null;
  }
}

function writeStoredLanguage(language: Language): void {
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // Not persisted when storage is blocked; the choice still applies to the current page.
  }
}
