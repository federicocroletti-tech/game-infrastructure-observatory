"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from observatory.db.base import Base
from observatory.db.models.analysis import AnalysisResult
from observatory.db.models.incidents import Incident, IncidentUpdate, incident_components
from observatory.db.models.monitoring import HealthCheck, MetricMeasurement, MetricRollupHourly
from observatory.db.models.operations import JobHeartbeat, SourcePoll
from observatory.db.models.platforms import Component, ComponentStatusEvent, Platform
from observatory.db.models.regions import MonitoringRegion, Probe

__all__ = [
    "AnalysisResult",
    "Base",
    "Component",
    "ComponentStatusEvent",
    "HealthCheck",
    "Incident",
    "IncidentUpdate",
    "JobHeartbeat",
    "MetricMeasurement",
    "MetricRollupHourly",
    "MonitoringRegion",
    "Platform",
    "Probe",
    "SourcePoll",
    "incident_components",
]
