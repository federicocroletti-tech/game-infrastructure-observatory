"""Incident lifecycle vocabulary shared by official and synthetic-detection incidents."""

from __future__ import annotations

# Statuspage incident statuses (investigating, identified, monitoring) and maintenance statuses
# (in_progress, verifying), plus "detected" for incidents opened by synthetic monitoring.
ACTIVE_INCIDENT_STATUSES = frozenset(
    {"investigating", "identified", "monitoring", "in_progress", "verifying", "detected"}
)
UPCOMING_INCIDENT_STATUSES = frozenset({"scheduled"})
RESOLVED_INCIDENT_STATUSES = frozenset({"resolved", "postmortem", "completed", "recovered"})

# The source stopped listing a previously active incident without publishing a resolution.
NO_LONGER_LISTED = "no_longer_listed"


def is_active_status(status: str) -> bool:
    return status in ACTIVE_INCIDENT_STATUSES
