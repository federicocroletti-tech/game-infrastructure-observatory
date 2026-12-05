import type { TranslationKey } from '../../core/i18n/dictionary';
import type { IncidentImpact, IncidentKind, IncidentSource } from '../../core/models/incidents';

const INCIDENT_STATUS_KEYS = new Map<string, TranslationKey>([
  ['investigating', 'incidentStatus.investigating'],
  ['identified', 'incidentStatus.identified'],
  ['monitoring', 'incidentStatus.monitoring'],
  ['in_progress', 'incidentStatus.in_progress'],
  ['verifying', 'incidentStatus.verifying'],
  ['detected', 'incidentStatus.detected'],
  ['scheduled', 'incidentStatus.scheduled'],
  ['resolved', 'incidentStatus.resolved'],
  ['postmortem', 'incidentStatus.postmortem'],
  ['completed', 'incidentStatus.completed'],
  ['recovered', 'incidentStatus.recovered'],
  ['no_longer_listed', 'incidentStatus.no_longer_listed'],
]);

/** Translation key for a lifecycle status; null for a status this UI does not know (shown raw). */
export function incidentStatusKey(status: string): TranslationKey | null {
  return INCIDENT_STATUS_KEYS.get(status) ?? null;
}

export function impactKey(impact: IncidentImpact): TranslationKey {
  return `impact.${impact}`;
}

export function incidentSourceKey(source: IncidentSource): TranslationKey {
  return `incidentSource.${source}`;
}

export function incidentKindKey(kind: IncidentKind): TranslationKey {
  return `incidentKind.${kind}`;
}
