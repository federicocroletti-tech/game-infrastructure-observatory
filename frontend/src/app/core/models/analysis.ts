// Mirrors observatory.schemas.analysis and the analysis enums.

import type { LocalizedText } from './common';

export const SEVERITIES = ['info', 'warning', 'critical'] as const;
export type Severity = (typeof SEVERITIES)[number];

export type ConfidenceLevel = 'low' | 'medium' | 'high';

export type AnalysisScope = 'platform' | 'cross_platform' | 'probe' | 'region';

export type EvidenceKind = 'metric' | 'official' | 'observation' | 'absence';

export interface EvidenceOut {
  readonly kind: EvidenceKind;
  readonly text: LocalizedText;
  readonly metric: string | null;
  readonly value: number | null;
  readonly baseline: number | null;
  readonly unit: string | null;
  readonly check_id: string | null;
  readonly region_id: string | null;
}

export interface CauseOut {
  readonly text: LocalizedText;
  readonly likelihood: ConfidenceLevel;
}

export interface ConfidenceOut {
  readonly level: ConfidenceLevel;
  readonly score: number;
}

export interface FindingOut {
  readonly id: number;
  readonly rule: string;
  readonly scope: AnalysisScope;
  readonly platform_id: string | null;
  readonly platforms_involved: string[];
  readonly severity: Severity;
  readonly confidence: ConfidenceOut;
  readonly title: LocalizedText;
  readonly summary: LocalizedText;
  readonly symptoms: LocalizedText[];
  readonly evidence: EvidenceOut[];
  readonly possible_causes: CauseOut[];
  readonly missing_information: LocalizedText[];
  readonly correlation_note: LocalizedText | null;
  readonly affected_categories: string[];
  readonly affected_checks: string[];
  readonly regions: string[];
  readonly probes: string[];
  readonly related_incident_ids: number[];
  readonly detected_incident_id: number | null;
  readonly window_start: string;
  readonly window_end: string;
  readonly first_detected_at: string;
  readonly last_detected_at: string;
  readonly resolved_at: string | null;
  readonly is_active: boolean;
}

export interface AnalysisPageOut {
  readonly items: FindingOut[];
  readonly total: number;
  readonly limit: number;
  readonly offset: number;
  readonly last_run_at: string | null;
}
