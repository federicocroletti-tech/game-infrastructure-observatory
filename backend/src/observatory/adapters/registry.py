"""Adapter registry: one independent adapter per monitored platform."""

from __future__ import annotations

from observatory.adapters.base import PlatformAdapter
from observatory.adapters.epic_games import EpicGamesAdapter
from observatory.adapters.playstation import PlayStationAdapter
from observatory.adapters.steam import SteamAdapter
from observatory.adapters.xbox import XboxAdapter

ADAPTER_CLASSES: tuple[type[PlatformAdapter], ...] = (
    PlayStationAdapter,
    XboxAdapter,
    SteamAdapter,
    EpicGamesAdapter,
)


def build_adapters() -> dict[str, PlatformAdapter]:
    adapters = [adapter_cls() for adapter_cls in ADAPTER_CLASSES]
    return {adapter.platform_id: adapter for adapter in adapters}
