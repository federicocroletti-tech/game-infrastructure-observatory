import { DOCUMENT } from '@angular/common';
import { DestroyRef, Injectable, inject, signal } from '@angular/core';

/** Whether the page is in the foreground. Polling pauses while it is hidden. */
@Injectable({ providedIn: 'root' })
export class PageVisibility {
  private readonly document = inject(DOCUMENT);
  readonly visible = signal(isVisible(this.document));

  constructor() {
    const onChange = (): void => this.visible.set(isVisible(this.document));
    this.document.addEventListener('visibilitychange', onChange);
    inject(DestroyRef).onDestroy(() =>
      this.document.removeEventListener('visibilitychange', onChange),
    );
  }
}

export function isVisible(document: Document): boolean {
  return document.visibilityState !== 'hidden';
}
