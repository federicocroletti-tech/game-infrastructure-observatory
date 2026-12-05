import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import type {
  AvailabilityResponse,
  ErrorsResponse,
  GroupBy,
  LatencyResponse,
} from '../models/metrics';
import type { AnalysisPageOut, FindingOut, Severity } from '../models/analysis';
import type {
  ComponentCategory,
  ComponentSource,
  HealthStatus,
  Page,
} from '../models/common';
import type {
  IncidentDetailOut,
  IncidentKind,
  IncidentOut,
  IncidentSource,
} from '../models/incidents';
import type { HealthOut, RegionOut } from '../models/operations';
import type {
  ComponentOut,
  OverviewOut,
  PlatformDetailOut,
  PlatformOut,
} from '../models/status';
import { toHttpParams } from './query-params';

const API_BASE = '/api/v1';

export type IncidentState = 'active' | 'upcoming' | 'resolved' | 'all';
export type FindingState = 'active' | 'resolved' | 'all';

export interface ComponentsQuery {
  readonly category: ComponentCategory | null;
  readonly source: ComponentSource | null;
  readonly status: HealthStatus | null;
  readonly limit: number;
  readonly offset: number;
}

export interface IncidentsQuery {
  readonly state: IncidentState;
  readonly platform_id: string | null;
  readonly source: IncidentSource | null;
  readonly kind: IncidentKind | null;
  readonly limit: number;
  readonly offset: number;
}

export interface MetricsQuery {
  /** ISO-8601 with timezone, inclusive start. */
  readonly from: string;
  /** ISO-8601 with timezone, exclusive end. */
  readonly to: string;
  readonly group_by: GroupBy;
  readonly bucket_seconds: number | null;
}

export interface AnalysisQuery {
  readonly state: FindingState;
  readonly platform_id: string | null;
  readonly severity: Severity | null;
  readonly limit: number;
  readonly offset: number;
}

/** Typed client for the public read API (`/api/v1`). The dev proxy and nginx forward `/api`. */
@Injectable({ providedIn: 'root' })
export class ObservatoryApi {
  private readonly http = inject(HttpClient);

  overview(): Observable<OverviewOut> {
    return this.http.get<OverviewOut>(`${API_BASE}/overview`);
  }

  platforms(): Observable<PlatformOut[]> {
    return this.http.get<PlatformOut[]>(`${API_BASE}/platforms`);
  }

  platform(id: string): Observable<PlatformDetailOut> {
    return this.http.get<PlatformDetailOut>(`${API_BASE}/platforms/${encodeURIComponent(id)}`);
  }

  components(platformId: string, query: ComponentsQuery): Observable<Page<ComponentOut>> {
    return this.http.get<Page<ComponentOut>>(
      `${API_BASE}/platforms/${encodeURIComponent(platformId)}/components`,
      { params: toHttpParams({ ...query }) },
    );
  }

  incidents(query: IncidentsQuery): Observable<Page<IncidentOut>> {
    return this.http.get<Page<IncidentOut>>(`${API_BASE}/incidents`, {
      params: toHttpParams({ ...query }),
    });
  }

  incident(id: number): Observable<IncidentDetailOut> {
    return this.http.get<IncidentDetailOut>(`${API_BASE}/incidents/${id}`);
  }

  latency(query: MetricsQuery): Observable<LatencyResponse> {
    return this.http.get<LatencyResponse>(`${API_BASE}/metrics/latency`, {
      params: toHttpParams({ ...query }),
    });
  }

  availability(query: MetricsQuery): Observable<AvailabilityResponse> {
    return this.http.get<AvailabilityResponse>(`${API_BASE}/metrics/availability`, {
      params: toHttpParams({ ...query }),
    });
  }

  errors(query: MetricsQuery): Observable<ErrorsResponse> {
    return this.http.get<ErrorsResponse>(`${API_BASE}/metrics/errors`, {
      params: toHttpParams({ ...query }),
    });
  }

  regions(): Observable<RegionOut[]> {
    return this.http.get<RegionOut[]>(`${API_BASE}/regions`);
  }

  analysis(query: AnalysisQuery): Observable<AnalysisPageOut> {
    return this.http.get<AnalysisPageOut>(`${API_BASE}/analysis`, {
      params: toHttpParams({ ...query }),
    });
  }

  finding(id: number): Observable<FindingOut> {
    return this.http.get<FindingOut>(`${API_BASE}/analysis/${id}`);
  }

  health(): Observable<HealthOut> {
    return this.http.get<HealthOut>(`${API_BASE}/health`);
  }
}
