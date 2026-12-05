// Mirrors observatory.schemas.operations (regions, probes, health).

import type { LocalizedText } from './common';

export type ProbeKind = 'embedded' | 'remote';

export type ProbeActivity = 'active' | 'stale' | 'never_seen' | 'disabled';

export interface ProbeOut {
  readonly id: string;
  readonly name: string;
  readonly kind: ProbeKind;
  readonly region_id: string;
  readonly enabled: boolean;
  readonly last_seen_at: string | null;
  readonly activity: ProbeActivity;
}

export interface RegionOut {
  readonly id: string;
  readonly name: LocalizedText;
  readonly active_probes: number;
  readonly coverage: 'active' | 'no_active_probe';
  readonly probes: ProbeOut[];
}

export interface JobHealthOut {
  readonly name: string;
  readonly expected_interval_seconds: number;
  readonly last_success_at: string | null;
  readonly last_finished_at: string | null;
  readonly last_error: string | null;
  readonly run_count: number;
  readonly failure_count: number;
  readonly overdue: boolean;
}

export interface ComponentHealthOut {
  readonly status: 'ok' | 'degraded' | 'down' | 'not_started';
  readonly detail: string | null;
}

export interface HealthOut {
  readonly status: 'ok' | 'degraded' | 'down';
  readonly version: string;
  readonly time: string;
  readonly database: ComponentHealthOut;
  readonly worker: ComponentHealthOut;
  readonly jobs: JobHealthOut[];
}
