import { Component, computed, input } from '@angular/core';

import { DateTimePipe } from '../../core/format/format.pipes';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import type { PlatformOut, SourceOut } from '../../core/models/status';
import type { TranslationKey } from '../../core/i18n/dictionary';

/**
 * What a platform's source does and does not cover. The text explains the limits in plain words,
 * so readers do not mistake an observed check for an official status.
 */
@Component({
  selector: 'app-source-info',
  imports: [DateTimePipe, LocalizedPipe, TranslatePipe],
  template: `
    <section class="source-info">
      <p class="intro">{{ noteKey() | t }}</p>
      <dl class="facts">
        <dt>{{ 'source.kind' | t }}</dt>
        <dd>{{ kindKey() | t }}</dd>
        <dt>{{ 'source.name' | t }}</dt>
        <dd>{{ source().name }}</dd>
        <dt>{{ 'source.statusPage' | t }}</dt>
        <dd>
          @if (source().official_status_page_url; as url) {
            <a [href]="url" target="_blank" rel="noopener noreferrer">{{ url }}</a>
          } @else {
            <span class="muted">{{ 'common.none' | t }}</span>
          }
        </dd>
        <dt>{{ 'source.documentation' | t }}</dt>
        <dd>
          @if (source().documentation_url; as url) {
            <a [href]="url" target="_blank" rel="noopener noreferrer">{{ url }}</a>
          } @else {
            <span class="muted">{{ 'common.none' | t }}</span>
          }
        </dd>
        <dt>{{ 'source.lastPoll' | t }}</dt>
        <dd>{{ source().last_poll_at | dateTime }}</dd>
        <dt>{{ 'source.lastSuccess' | t }}</dt>
        <dd>{{ source().last_poll_success_at | dateTime }}</dd>
      </dl>
      @if (source().last_poll_error; as error) {
        <p class="poll-error">{{ 'source.lastError' | t }}: {{ error }}</p>
      }
      <h4>{{ 'source.limitations' | t }}</h4>
      @if (source().limitations.length > 0) {
        <ul>
          @for (item of source().limitations; track $index) {
            <li>{{ item | localized }}</li>
          }
        </ul>
      } @else {
        <p class="muted">{{ 'common.none' | t }}</p>
      }
    </section>
  `,
  styles: `
    .facts {
      display: grid;
      grid-template-columns: max-content 1fr;
      gap: 0.3rem 1rem;
      margin: 0.75rem 0;
    }

    dt {
      color: var(--mat-sys-on-surface-variant);
    }

    dd {
      margin: 0;
      overflow-wrap: anywhere;
    }

    .intro {
      margin: 0;
    }

    .poll-error {
      color: var(--status-major_outage);
    }

    h4 {
      margin: 0.75rem 0 0.25rem;
    }

    ul {
      margin: 0;
      padding-left: 1.2rem;
    }
  `,
})
export class SourceInfo {
  readonly platform = input.required<PlatformOut>();

  protected readonly source = computed<SourceOut>(() => this.platform().source);
  protected readonly kindKey = computed<TranslationKey>(() =>
    this.source().kind === 'statuspage_api' ? 'sourceKind.statuspage_api' : 'sourceKind.synthetic_only',
  );
  protected readonly noteKey = computed<TranslationKey>(() =>
    this.source().kind === 'statuspage_api' ? 'sources.kindNote.statuspage_api' : 'sources.kindNote.synthetic_only',
  );
}
