import type { Language } from './language';

export type Dictionary = Readonly<Record<string, string | undefined>>;
export type TranslationParams = Readonly<Record<string, string | number>>;

/**
 * Looks `key` up in the requested language, then in English, and finally returns the key itself so
 * that a missing text is visible rather than blank. `{name}` placeholders are filled from `params`.
 */
export function translateWith(
  dictionaries: Readonly<Record<Language, Dictionary>>,
  language: Language,
  key: string,
  params: TranslationParams = {},
): string {
  const template = dictionaries[language][key] ?? dictionaries.en[key] ?? key;
  return template.replace(/\{(\w+)\}/g, (placeholder: string, name: string) =>
    name in params ? String(params[name]) : placeholder,
  );
}
