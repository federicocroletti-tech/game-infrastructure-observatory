import { Title } from '@angular/platform-browser';
import { ActivatedRouteSnapshot, RouterStateSnapshot, TitleStrategy } from '@angular/router';
import { Injectable, effect, inject } from '@angular/core';

import { LanguageService } from './i18n/language';
import { TranslationKey, isTranslationKey } from './i18n/dictionary';
import { Translator } from './i18n/translator';

/** Document title: the page name from the route's `titleKey`, kept in the current language. */
@Injectable({ providedIn: 'root' })
export class ObservatoryTitleStrategy extends TitleStrategy {
  private readonly title = inject(Title);
  private readonly translator = inject(Translator);
  private pageKey: TranslationKey | null = null;

  constructor() {
    super();
    const languages = inject(LanguageService);
    effect(() => {
      languages.language();
      this.apply();
    });
  }

  override updateTitle(snapshot: RouterStateSnapshot): void {
    this.pageKey = keyOf(snapshot);
    this.apply();
  }

  private apply(): void {
    const app = this.translator.t('app.name');
    this.title.setTitle(this.pageKey ? `${this.translator.t(this.pageKey)} · ${app}` : app);
  }
}

function keyOf(snapshot: RouterStateSnapshot): TranslationKey | null {
  let key: TranslationKey | null = null;
  let route: ActivatedRouteSnapshot | null = snapshot.root;
  while (route) {
    const value: unknown = route.data['titleKey'];
    if (isTranslationKey(value)) {
      key = value;
    }
    route = route.firstChild;
  }
  return key;
}
