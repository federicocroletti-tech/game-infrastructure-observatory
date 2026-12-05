import type { TranslationKey } from '../../core/i18n/dictionary';
import type { AnalysisScope, ConfidenceLevel, EvidenceKind, Severity } from '../../core/models/analysis';

export function severityKey(severity: Severity): TranslationKey {
  return `severity.${severity}`;
}

export function confidenceKey(level: ConfidenceLevel): TranslationKey {
  return `confidence.${level}`;
}

export function evidenceKindKey(kind: EvidenceKind): TranslationKey {
  return `evidenceKind.${kind}`;
}

export function scopeKey(scope: AnalysisScope): TranslationKey {
  return `scope.${scope}`;
}
