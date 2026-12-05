import { Component, computed, inject, input } from '@angular/core';
import { RouterLink } from '@angular/router';

import { DateTimePipe, PercentPipe } from '../../core/format/format.pipes';
import { formatCount } from '../../core/format/formatters';
import type { TranslationKey } from '../../core/i18n/dictionary';
import { LanguageService } from '../../core/i18n/language';
import { LocalizedPipe, TranslatePipe } from '../../core/i18n/translate';
import { Translator } from '../../core/i18n/translator';
import type { EvidenceOut, FindingOut } from '../../core/models/analysis';
import { componentCategoryKey } from '../../core/status/status-presentation';
import { confidenceKey, evidenceKindKey, scopeKey, severityKey } from './analysis-labels';

/**
 * A correlation finding. Compact cards link to the detail page. The detailed view shows the evidence,
 * possible causes (hypotheses, never certain) and the information that is still missing.
 */
@Component({
  selector: 'app-finding-card',
  imports: [DateTimePipe, LocalizedPipe, PercentPipe, RouterLink, TranslatePipe],
  templateUrl: './finding-card.html',
  styleUrl: './finding-card.scss',
})
export class FindingCard {
  readonly finding = input.required<FindingOut>();
  readonly detailed = input(false);

  private readonly languages = inject(LanguageService);
  private readonly translator = inject(Translator);

  protected readonly severityKey = computed<TranslationKey>(() =>
    severityKey(this.finding().severity),
  );
  protected readonly severityClass = computed(() => `badge-severity-${this.finding().severity}`);
  protected readonly confidenceKey = computed<TranslationKey>(() =>
    confidenceKey(this.finding().confidence.level),
  );
  protected readonly scopeKey = computed<TranslationKey>(() => scopeKey(this.finding().scope));
  protected readonly scorePercent = computed(() => this.finding().confidence.score * 100);
  protected readonly platforms = computed(() => this.finding().platforms_involved.join(', '));
  protected readonly categories = computed(() =>
    this.finding().affected_categories.map((value) => ({
      value,
      key: componentCategoryKey(value),
    })),
  );
  protected readonly evidence = computed(() =>
    this.finding().evidence.map((item) => ({
      kindKey: evidenceKindKey(item.kind),
      text: item.text,
      metric: this.metricText(item),
    })),
  );
  protected readonly causes = computed(() =>
    this.finding().possible_causes.map((cause) => ({
      text: cause.text,
      likelihoodKey: confidenceKey(cause.likelihood),
    })),
  );

  private metricText(item: EvidenceOut): string | null {
    if (item.value === null) {
      return null;
    }
    const locale = this.languages.locale();
    const unit = item.unit ? ` ${item.unit}` : '';
    const value = `${formatCount(item.value, locale)}${unit}`;
    if (item.baseline === null) {
      return value;
    }
    const baseline = `${this.translator.t('analysis.baseline')}: ${formatCount(item.baseline, locale)}${unit}`;
    return `${value} (${baseline})`;
  }
}
