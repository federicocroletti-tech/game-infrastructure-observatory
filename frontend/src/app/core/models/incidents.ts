// Mirrors observatory.schemas.incidents.

import type { ComponentCategory, LocalizedText } from './common';

export type IncidentSource = 'official' | 'synthetic_detection';

export type IncidentKind = 'incident' | 'maintenance';

export type IncidentImpact = 'none' | 'minor' | 'major' | 'critical' | 'unknown';

export interface AffectedComponentOut {
  readonly id: number;
  readonly name: string;
  readonly group_name: string | null;
  readonly category: ComponentCategory;
}

export interface IncidentOut {
  readonly id: number;
  readonly platform_id: string;
  readonly platform_name: string;
  readonly source: IncidentSource;
  readonly source_label: string;
  readonly kind: IncidentKind;
  readonly title: string;
  readonly title_i18n: LocalizedText | null;
  readonly status: string;
  readonly impact: IncidentImpact;
  readonly is_active: boolean;
  readonly started_at: string;
  readonly resolved_at: string | null;
  readonly scheduled_for: string | null;
  readonly scheduled_until: string | null;
  readonly duration_seconds: number | null;
  readonly timeline_consistent: boolean;
  readonly url: string | null;
  readonly last_seen_at: string;
  readonly components: AffectedComponentOut[];
  readonly affected_categories: ComponentCategory[];
}

export interface IncidentUpdateOut {
  readonly id: number;
  readonly status: string;
  readonly body: string;
  readonly body_i18n: LocalizedText | null;
  readonly published_at: string;
}

export interface IncidentDetailOut extends IncidentOut {
  readonly updates: IncidentUpdateOut[];
}
