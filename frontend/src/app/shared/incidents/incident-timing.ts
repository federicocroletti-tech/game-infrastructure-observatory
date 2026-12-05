import type { IncidentOut } from '../../core/models/incidents';

/** How an incident duration is shown: the API value is trusted only when the timeline is consistent. */
export type DurationView =
  | { readonly kind: 'ongoing'; readonly seconds: number }
  | { readonly kind: 'closed'; readonly seconds: number }
  | { readonly kind: 'unknown' };

export function durationView(
  incident: Pick<IncidentOut, 'is_active' | 'duration_seconds' | 'timeline_consistent'>,
): DurationView {
  if (!incident.timeline_consistent || incident.duration_seconds === null) {
    return { kind: 'unknown' };
  }
  return incident.is_active
    ? { kind: 'ongoing', seconds: incident.duration_seconds }
    : { kind: 'closed', seconds: incident.duration_seconds };
}
