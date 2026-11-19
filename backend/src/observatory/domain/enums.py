"""Domain enumerations shared by adapters, persistence, analysis and the API."""

from __future__ import annotations

from enum import StrEnum


class HealthStatus(StrEnum):
    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    PARTIAL_OUTAGE = "partial_outage"
    MAJOR_OUTAGE = "major_outage"
    MAINTENANCE = "maintenance"
    UNKNOWN = "unknown"

    @property
    def severity(self) -> int:
        """Ordering used for worst-of aggregation. ``UNKNOWN`` has no severity."""
        return _STATUS_SEVERITY[self]


_STATUS_SEVERITY: dict[HealthStatus, int] = {
    HealthStatus.UNKNOWN: -1,
    HealthStatus.OPERATIONAL: 0,
    HealthStatus.MAINTENANCE: 1,
    HealthStatus.DEGRADED: 2,
    HealthStatus.PARTIAL_OUTAGE: 3,
    HealthStatus.MAJOR_OUTAGE: 4,
}


class Freshness(StrEnum):
    LIVE = "live"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class StatusBasis(StrEnum):
    OFFICIAL = "official"
    SYNTHETIC = "synthetic"
    NONE = "none"


class ComponentCategory(StrEnum):
    WEB = "web"
    API = "api"
    LOGIN = "login"
    MULTIPLAYER = "multiplayer"
    STORE = "store"
    DOWNLOADS = "downloads"
    SOCIAL = "social"
    PAYMENTS = "payments"
    STATUS_PAGE = "status_page"
    OTHER = "other"


# Categories always reported for every platform, even when no source covers them.
CORE_CATEGORIES: tuple[ComponentCategory, ...] = (
    ComponentCategory.WEB,
    ComponentCategory.API,
    ComponentCategory.LOGIN,
    ComponentCategory.MULTIPLAYER,
)


class ComponentSource(StrEnum):
    OFFICIAL = "official"
    SYNTHETIC = "synthetic"


class SourceKind(StrEnum):
    STATUSPAGE_API = "statuspage_api"
    SYNTHETIC_ONLY = "synthetic_only"


class CheckOutcome(StrEnum):
    SUCCESS = "success"
    HTTP_ERROR = "http_error"
    TIMEOUT = "timeout"
    DNS_ERROR = "dns_error"
    CONNECTION_ERROR = "connection_error"
    TLS_ERROR = "tls_error"
    PROTOCOL_ERROR = "protocol_error"
    CONTENT_MISMATCH = "content_mismatch"
    # The certificate chain does not lead to a trusted root (typical of TLS inspection by a
    # proxy on the probe network): says nothing about the platform itself.
    UNTRUSTED_CERTIFICATE = "untrusted_certificate"
    BLOCKED = "blocked"
    RATE_LIMITED = "rate_limited"
    PROBE_ERROR = "probe_error"

    @property
    def is_success(self) -> bool:
        return self is CheckOutcome.SUCCESS

    @property
    def is_inconclusive(self) -> bool:
        """The probe could not judge the target (blocked, throttled or failed locally)."""
        return self in _INCONCLUSIVE_OUTCOMES

    @property
    def is_failure(self) -> bool:
        return not self.is_success and not self.is_inconclusive


_INCONCLUSIVE_OUTCOMES = frozenset(
    {
        CheckOutcome.UNTRUSTED_CERTIFICATE,
        CheckOutcome.BLOCKED,
        CheckOutcome.RATE_LIMITED,
        CheckOutcome.PROBE_ERROR,
    }
)
INCONCLUSIVE_OUTCOMES: tuple[CheckOutcome, ...] = tuple(sorted(_INCONCLUSIVE_OUTCOMES))
FAILURE_OUTCOMES: tuple[CheckOutcome, ...] = tuple(o for o in CheckOutcome if o.is_failure)
NETWORK_FAILURE_OUTCOMES = frozenset(
    {
        CheckOutcome.TIMEOUT,
        CheckOutcome.DNS_ERROR,
        CheckOutcome.CONNECTION_ERROR,
        CheckOutcome.TLS_ERROR,
    }
)


class IncidentSource(StrEnum):
    OFFICIAL = "official"
    SYNTHETIC_DETECTION = "synthetic_detection"


class IncidentKind(StrEnum):
    INCIDENT = "incident"
    MAINTENANCE = "maintenance"


class IncidentImpact(StrEnum):
    NONE = "none"
    MINOR = "minor"
    MAJOR = "major"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class ProbeKind(StrEnum):
    EMBEDDED = "embedded"
    REMOTE = "remote"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"info": 0, "warning": 1, "critical": 2}[self.value]


class ConfidenceLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AnalysisScope(StrEnum):
    PLATFORM = "platform"
    CROSS_PLATFORM = "cross_platform"
    PROBE = "probe"
    REGION = "region"
