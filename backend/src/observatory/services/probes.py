"""Probe registration and authentication.

A probe's region is fixed when it is registered and stamped server-side on every measurement,
so data collected in one region can never be attributed to another.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from observatory.config import Settings
from observatory.db.models import MonitoringRegion, Probe
from observatory.domain.enums import ProbeKind
from observatory.timeutils import utcnow


class ProbeConfigurationError(RuntimeError):
    pass


class ProbeConflictError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProbeIdentity:
    id: str
    region_id: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token() -> str:
    return secrets.token_urlsafe(32)


async def _require_region(session: AsyncSession, region_id: str) -> MonitoringRegion:
    region = await session.get(MonitoringRegion, region_id)
    if region is None:
        valid = ", ".join(await session.scalars(select(MonitoringRegion.id)))
        raise ProbeConfigurationError(f"unknown region {region_id!r}; valid regions: {valid}")
    return region


async def ensure_embedded_probe(session: AsyncSession, settings: Settings) -> ProbeIdentity | None:
    if not settings.embedded_probe_enabled:
        return None
    if not settings.probe_region:
        raise ProbeConfigurationError(
            "PROBE_REGION must name the region where the worker physically runs "
            "(e.g. europe); it is never guessed"
        )
    await _require_region(session, settings.probe_region)
    probe = await session.get(Probe, settings.probe_id)
    if probe is None:
        probe = Probe(
            id=settings.probe_id,
            region_id=settings.probe_region,
            kind=ProbeKind.EMBEDDED,
            name=settings.probe_name,
            enabled=True,
        )
        session.add(probe)
    elif probe.kind is not ProbeKind.EMBEDDED:
        raise ProbeConfigurationError(f"probe id {probe.id!r} belongs to a remote probe")
    elif probe.region_id != settings.probe_region:
        raise ProbeConfigurationError(
            f"probe {probe.id!r} is registered in region {probe.region_id!r}: its history "
            f"cannot be re-attributed to {settings.probe_region!r}. Use a new PROBE_ID."
        )
    probe.name = settings.probe_name
    probe.enabled = True
    probe.last_seen_at = utcnow()
    await session.flush()
    return ProbeIdentity(probe.id, probe.region_id)


async def register_remote_probe(
    session: AsyncSession, *, probe_id: str, region_id: str, name: str
) -> tuple[Probe, str]:
    await _require_region(session, region_id)
    if await session.get(Probe, probe_id) is not None:
        raise ProbeConflictError(f"probe {probe_id!r} already exists")
    token = generate_token()
    probe = Probe(
        id=probe_id,
        region_id=region_id,
        kind=ProbeKind.REMOTE,
        name=name,
        enabled=True,
        token_hash=hash_token(token),
    )
    session.add(probe)
    await session.flush()
    return probe, token


async def rotate_probe_token(session: AsyncSession, probe: Probe) -> str:
    if probe.kind is not ProbeKind.REMOTE:
        raise ProbeConflictError("only remote probes authenticate with a token")
    token = generate_token()
    probe.token_hash = hash_token(token)
    await session.flush()
    return token


async def authenticate_probe(session: AsyncSession, token: str) -> Probe | None:
    digest = hash_token(token)
    probe = await session.scalar(select(Probe).where(Probe.token_hash == digest))
    if probe is None or not probe.enabled or probe.token_hash is None:
        return None
    # Constant-time comparison as defence in depth (the lookup already matched the digest).
    return probe if hmac.compare_digest(probe.token_hash, digest) else None
