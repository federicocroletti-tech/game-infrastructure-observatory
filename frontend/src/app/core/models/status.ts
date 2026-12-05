// Mirrors observatory.schemas.status (platforms, categories, components, overview).

import type {
  CheckOutcome,
  ComponentCategory,
  ComponentSource,
  HealthStatus,
  LocalizedText,
  SourceKind,
  StatusReadingOut,
} from './common';

export interface SourceOut {
  readonly kind: SourceKind;
  readonly name: string;
  readonly url: string | null;
  readonly documentation_url: string | null;
  readonly official_status_page_url: string | null;
  readonly limitations: LocalizedText[];
  readonly last_poll_at: string | null;
  readonly last_poll_success_at: string | null;
  readonly last_poll_error: string | null;
}

export interface ProbeObservationOut {
  readonly probe_id: string;
  readonly region_id: string;
  readonly status: HealthStatus;
  readonly last_measured_at: string | null;
  readonly last_outcome: CheckOutcome | null;
}

export interface ComponentOut {
  readonly id: number;
  readonly key: string;
  readonly source: ComponentSource;
  readonly name: string;
  readonly name_i18n: LocalizedText | null;
  readonly group_name: string | null;
  readonly category: ComponentCategory;
  readonly description_i18n: LocalizedText | null;
  readonly reading: StatusReadingOut;
  readonly status_raw: string | null;
  readonly status_changed_at: string | null;
  readonly check_id: string | null;
  readonly target: string | null;
  readonly verifies: LocalizedText | null;
  readonly limitations: LocalizedText[];
  readonly last_outcome: CheckOutcome | null;
  readonly last_http_status: number | null;
  readonly last_total_ms: number | null;
  readonly last_error: string | null;
  readonly inconclusive_reason: CheckOutcome | null;
  readonly observations: ProbeObservationOut[];
}

export interface CategoryOut {
  readonly category: ComponentCategory;
  readonly effective: StatusReadingOut;
  readonly official: StatusReadingOut | null;
  readonly observed: StatusReadingOut | null;
  readonly divergent: boolean;
  readonly official_components: number;
  readonly synthetic_checks: number;
  readonly note: LocalizedText | null;
}

export interface StatusCounts {
  readonly operational: number;
  readonly degraded: number;
  readonly partial_outage: number;
  readonly major_outage: number;
  readonly maintenance: number;
  readonly unknown: number;
  readonly stale: number;
  readonly total: number;
}

export interface PlatformOut {
  readonly id: string;
  readonly name: string;
  readonly vendor: string;
  readonly homepage_url: string;
  readonly source: SourceOut;
  readonly effective: StatusReadingOut;
  readonly official: StatusReadingOut | null;
  readonly official_description: string | null;
  readonly observed: StatusReadingOut | null;
  readonly categories: CategoryOut[];
  readonly component_counts: StatusCounts;
  readonly active_incidents: number;
  readonly upcoming_maintenances: number;
  readonly last_updated_at: string | null;
}

export interface PlatformDetailOut extends PlatformOut {
  readonly attention_components: ComponentOut[];
}

export interface OverviewOut {
  readonly generated_at: string;
  readonly platforms_monitored: number;
  readonly services: StatusCounts;
  readonly active_incidents: number;
  readonly upcoming_maintenances: number;
  readonly active_findings: number;
  readonly last_updated_at: string | null;
  readonly platforms: PlatformOut[];
}
