"""Time-series queries over synthetic measurements (raw data or hourly rollups)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import DateTime, Interval, Select, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from observatory.db.models import (
    HealthCheck,
    MetricMeasurement,
    MetricRollupHourly,
    MonitoringRegion,
    Platform,
    Probe,
)
from observatory.domain.enums import (
    FAILURE_OUTCOMES,
    INCONCLUSIVE_OUTCOMES,
    CheckOutcome,
    ComponentCategory,
)
from observatory.domain.i18n import LocalizedText, lt, untranslated
from observatory.schemas.metrics import (
    AvailabilityPoint,
    AvailabilityResponse,
    AvailabilitySeries,
    AvailabilitySummary,
    ErrorPoint,
    ErrorSeries,
    ErrorsResponse,
    ErrorSummary,
    GroupBy,
    LatencyPoint,
    LatencyResponse,
    LatencySeries,
    LatencySummary,
    MetricsMeta,
)
from observatory.services.labels import CATEGORY_LABELS

ORIGIN = datetime(2000, 1, 1, tzinfo=UTC)
MAX_POINTS = 1500
AUTO_BUCKETS: tuple[tuple[timedelta, int], ...] = (
    (timedelta(hours=3), 60),
    (timedelta(hours=12), 300),
    (timedelta(days=2), 900),
    (timedelta(days=7), 3600),
    (timedelta(days=31), 21_600),
)

LATENCY_NOTE = lt(
    "Latency is computed on successful samples only (total request time).",
    "La latenza è calcolata solo sui campioni riusciti (tempo totale della richiesta).",
)
AVAILABILITY_NOTE = lt(
    "Availability = successes / (successes + failures). Inconclusive samples (blocked, rate "
    "limited, untrusted certificate, probe errors) are excluded and reported separately.",
    "Disponibilità = successi / (successi + fallimenti). I campioni inconclusivi (bloccati, "
    "limitati, certificato non attendibile, errori della probe) sono esclusi e indicati a parte.",
)
ROLLUP_NOTE = lt(
    "Older than the raw retention: hourly aggregates are used and percentiles are approximated.",
    "Oltre la retention dei dati grezzi: si usano aggregati orari e i percentili sono "
    "approssimati.",
)


class MetricsRangeError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MetricsQuery:
    start: datetime
    end: datetime
    group_by: GroupBy = "platform"
    bucket_seconds: int | None = None
    platform_id: str | None = None
    check_id: str | None = None
    category: ComponentCategory | None = None
    region_id: str | None = None
    probe_id: str | None = None


@dataclass(frozen=True, slots=True)
class _Plan:
    query: MetricsQuery
    bucket: timedelta
    use_raw: bool

    def meta(self, notes: list[LocalizedText]) -> MetricsMeta:
        return MetricsMeta(
            start=self.query.start,
            end=self.query.end,
            bucket_seconds=int(self.bucket.total_seconds()),
            group_by=self.query.group_by,
            source="raw" if self.use_raw else "hourly_rollup",
            approximate_percentiles=not self.use_raw,
            notes=notes if self.use_raw else [*notes, ROLLUP_NOTE],
        )

    def buckets(self) -> list[datetime]:
        step = self.bucket
        first = ORIGIN + ((self.query.start - ORIGIN) // step) * step
        result = []
        current = first
        while current < self.query.end:
            result.append(current)
            current += step
        return result


def _round(value: Any, digits: int = 2) -> float | None:
    return None if value is None else round(float(value), digits)


def _ratio_pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 3) if whole else None


class MetricsService:
    def __init__(self, session: AsyncSession, *, raw_retention_days: int, now: datetime) -> None:
        self._session = session
        self._raw_retention = timedelta(days=raw_retention_days)
        self._now = now

    def plan(self, query: MetricsQuery) -> _Plan:
        if query.end <= query.start:
            raise MetricsRangeError("'from' must be earlier than 'to'")
        span = query.end - query.start
        if span > timedelta(days=366):
            raise MetricsRangeError("the time range cannot exceed 366 days")
        use_raw = query.start >= self._now - self._raw_retention
        if query.bucket_seconds is None:
            seconds = next((size for limit, size in AUTO_BUCKETS if span <= limit), 86_400)
            if not use_raw:
                seconds = max(seconds, 3600)
        else:
            seconds = query.bucket_seconds
            if not use_raw and seconds < 3600:
                raise MetricsRangeError(
                    "ranges older than the raw data retention use hourly aggregates: "
                    "bucket_seconds must be at least 3600"
                )
        if span.total_seconds() / seconds > MAX_POINTS:
            raise MetricsRangeError(
                f"bucket too small for the range: at most {MAX_POINTS} points per series"
            )
        return _Plan(query, timedelta(seconds=seconds), use_raw)

    # -------------------------------------------------------------- query helpers

    def _model(self, plan: _Plan) -> Any:
        return MetricMeasurement if plan.use_raw else MetricRollupHourly

    def _key(self, plan: _Plan) -> ColumnElement[Any]:
        model = self._model(plan)
        column = {
            "platform": model.platform_id,
            "check": model.check_id,
            "category": model.category,
            "region": model.region_id,
            "probe": model.probe_id,
        }[plan.query.group_by]
        return column.label("key")  # type: ignore[no-any-return]

    def _time(self, plan: _Plan) -> ColumnElement[datetime]:
        model = self._model(plan)
        column = model.measured_at if plan.use_raw else model.bucket_start
        return func.date_bin(
            literal(plan.bucket, Interval()), column, literal(ORIGIN, DateTime(timezone=True))
        ).label("t")

    def _filtered[T: tuple[Any, ...]](self, statement: Select[T], plan: _Plan) -> Select[T]:
        model = self._model(plan)
        query = plan.query
        time_column = model.measured_at if plan.use_raw else model.bucket_start
        statement = statement.where(time_column >= query.start, time_column < query.end)
        for column, value in (
            (model.platform_id, query.platform_id),
            (model.check_id, query.check_id),
            (model.category, query.category),
            (model.region_id, query.region_id),
            (model.probe_id, query.probe_id),
        ):
            if value is not None:
                statement = statement.where(column == value)
        return statement

    async def _labels(self, group_by: GroupBy, keys: Iterable[str]) -> dict[str, LocalizedText]:
        keys = set(keys)
        if not keys:
            return {}
        if group_by == "category":
            return {key: CATEGORY_LABELS[ComponentCategory(key)] for key in keys}
        if group_by == "check":
            checks = await self._session.execute(
                select(HealthCheck.id, HealthCheck.name_i18n).where(HealthCheck.id.in_(keys))
            )
            return {row[0]: row[1] for row in checks}
        if group_by == "region":
            regions = await self._session.execute(
                select(MonitoringRegion.id, MonitoringRegion.name).where(
                    MonitoringRegion.id.in_(keys)
                )
            )
            return {row[0]: row[1] for row in regions}
        model = Platform if group_by == "platform" else Probe
        names = await self._session.execute(select(model.id, model.name).where(model.id.in_(keys)))
        return {row[0]: untranslated(row[1]) for row in names}

    @staticmethod
    def _key_text(value: Any) -> str:
        return value.value if isinstance(value, ComponentCategory) else str(value)

    # -------------------------------------------------------------- latency

    async def latency(self, query: MetricsQuery) -> LatencyResponse:
        plan = self.plan(query)
        key = self._key(plan)
        if plan.use_raw:
            ok_ms = case((MetricMeasurement.success.is_(True), MetricMeasurement.total_ms))
            aggregates: list[ColumnElement[Any]] = [
                func.avg(ok_ms),
                func.percentile_cont(0.5).within_group(ok_ms),
                func.percentile_cont(0.95).within_group(ok_ms),
                func.max(ok_ms),
                func.count(ok_ms),
            ]
        else:
            r = MetricRollupHourly
            weight = func.nullif(func.sum(r.latency_sample_count), 0)
            aggregates = [
                func.sum(r.latency_avg_ms * r.latency_sample_count) / weight,
                func.sum(r.latency_p50_ms * r.latency_sample_count) / weight,
                func.sum(r.latency_p95_ms * r.latency_sample_count) / weight,
                func.max(r.latency_max_ms),
                func.coalesce(func.sum(r.latency_sample_count), 0),
            ]
        t = self._time(plan)
        points_rows = await self._session.execute(
            self._filtered(select(t, key, *aggregates), plan).group_by(t, key).order_by(t)
        )
        summary_rows = await self._session.execute(
            self._filtered(select(key, *aggregates), plan).group_by(key)
        )
        by_key: dict[str, dict[datetime, LatencyPoint]] = defaultdict(dict)
        for row in points_rows:
            by_key[self._key_text(row[1])][row[0]] = LatencyPoint(
                t=row[0],
                avg_ms=_round(row[2]),
                p50_ms=_round(row[3]),
                p95_ms=_round(row[4]),
                max_ms=_round(row[5]),
                samples=int(row[6] or 0),
            )
        summaries = {
            self._key_text(row[0]): LatencySummary(
                avg_ms=_round(row[1]),
                p50_ms=_round(row[2]),
                p95_ms=_round(row[3]),
                samples=int(row[5] or 0),
            )
            for row in summary_rows
        }
        labels = await self._labels(query.group_by, summaries)
        buckets = plan.buckets()
        series = [
            LatencySeries(
                key=series_key,
                label=labels.get(series_key, untranslated(series_key)),
                points=[
                    by_key[series_key].get(
                        moment,
                        LatencyPoint(
                            t=moment, avg_ms=None, p50_ms=None, p95_ms=None, max_ms=None, samples=0
                        ),
                    )
                    for moment in buckets
                ],
                summary=summary,
            )
            for series_key, summary in sorted(summaries.items())
        ]
        return LatencyResponse(meta=plan.meta([LATENCY_NOTE]), series=series)

    # -------------------------------------------------------------- availability

    def _availability_aggregates(self, plan: _Plan) -> list[ColumnElement[Any]]:
        if plan.use_raw:
            m = MetricMeasurement
            return [
                func.count().filter(m.outcome == CheckOutcome.SUCCESS),
                func.count().filter(m.outcome.in_(FAILURE_OUTCOMES)),
                func.count().filter(m.outcome.in_(INCONCLUSIVE_OUTCOMES)),
            ]
        r = MetricRollupHourly
        return [
            func.coalesce(func.sum(r.success_count), 0),
            func.coalesce(func.sum(r.failure_count), 0),
            func.coalesce(func.sum(r.inconclusive_count), 0),
        ]

    async def availability(self, query: MetricsQuery) -> AvailabilityResponse:
        plan = self.plan(query)
        key = self._key(plan)
        t = self._time(plan)
        aggregates = self._availability_aggregates(plan)
        points_rows = await self._session.execute(
            self._filtered(select(t, key, *aggregates), plan).group_by(t, key).order_by(t)
        )
        by_key: dict[str, dict[datetime, AvailabilityPoint]] = defaultdict(dict)
        totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for row in points_rows:
            series_key = self._key_text(row[1])
            success, failure, inconclusive = int(row[2]), int(row[3]), int(row[4])
            by_key[series_key][row[0]] = AvailabilityPoint(
                t=row[0],
                availability_pct=_ratio_pct(success, success + failure),
                success=success,
                failure=failure,
                inconclusive=inconclusive,
            )
            for index, value in enumerate((success, failure, inconclusive)):
                totals[series_key][index] += value
        labels = await self._labels(query.group_by, totals)
        buckets = plan.buckets()
        series = [
            AvailabilitySeries(
                key=series_key,
                label=labels.get(series_key, untranslated(series_key)),
                points=[
                    by_key[series_key].get(
                        moment,
                        AvailabilityPoint(
                            t=moment, availability_pct=None, success=0, failure=0, inconclusive=0
                        ),
                    )
                    for moment in buckets
                ],
                summary=AvailabilitySummary(
                    availability_pct=_ratio_pct(success, success + failure),
                    success=success,
                    failure=failure,
                    inconclusive=inconclusive,
                ),
            )
            for series_key, (success, failure, inconclusive) in sorted(totals.items())
        ]
        return AvailabilityResponse(meta=plan.meta([AVAILABILITY_NOTE]), series=series)

    # -------------------------------------------------------------- errors

    async def errors(self, query: MetricsQuery) -> ErrorsResponse:
        plan = self.plan(query)
        key = self._key(plan)
        t = self._time(plan)
        counts: dict[str, dict[datetime, dict[str, int]]] = defaultdict(
            lambda: defaultdict(lambda: defaultdict(int))
        )
        if plan.use_raw:
            outcome = MetricMeasurement.outcome
            rows = await self._session.execute(
                self._filtered(select(t, key, outcome, func.count()), plan).group_by(
                    t, key, outcome
                )
            )
            for row in rows:
                counts[self._key_text(row[1])][row[0]][CheckOutcome(row[2]).value] += int(row[3])
        else:
            rows = await self._session.execute(
                self._filtered(select(t, key, MetricRollupHourly.outcome_counts), plan)
            )
            for row in rows:
                for outcome_name, value in (row[2] or {}).items():
                    counts[self._key_text(row[1])][row[0]][outcome_name] += int(value)

        failure_names = {outcome.value for outcome in FAILURE_OUTCOMES}
        inconclusive_names = {outcome.value for outcome in INCONCLUSIVE_OUTCOMES}
        labels = await self._labels(query.group_by, counts)
        buckets = plan.buckets()
        series = []
        for series_key in sorted(counts):
            totals: dict[str, int] = defaultdict(int)
            points = []
            for moment in buckets:
                by_outcome = dict(counts[series_key].get(moment, {}))
                total = sum(by_outcome.values())
                failures = sum(v for k, v in by_outcome.items() if k in failure_names)
                inconclusive = sum(v for k, v in by_outcome.items() if k in inconclusive_names)
                for name, value in by_outcome.items():
                    totals[name] += value
                points.append(
                    ErrorPoint(
                        t=moment,
                        total=total,
                        failures=failures,
                        failure_rate_pct=_ratio_pct(failures, total - inconclusive),
                        by_outcome={k: v for k, v in by_outcome.items() if k != "success"},
                    )
                )
            total = sum(totals.values())
            failures = sum(v for k, v in totals.items() if k in failure_names)
            inconclusive = sum(v for k, v in totals.items() if k in inconclusive_names)
            series.append(
                ErrorSeries(
                    key=series_key,
                    label=labels.get(series_key, untranslated(series_key)),
                    points=points,
                    summary=ErrorSummary(
                        total=total,
                        failures=failures,
                        inconclusive=inconclusive,
                        failure_rate_pct=_ratio_pct(failures, total - inconclusive),
                        by_outcome={k: v for k, v in totals.items() if k != "success"},
                    ),
                )
            )
        return ErrorsResponse(meta=plan.meta([AVAILABILITY_NOTE]), series=series)
