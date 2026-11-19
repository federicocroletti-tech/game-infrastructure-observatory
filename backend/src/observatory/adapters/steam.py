"""Steam: synthetic checks, including a documented key-less Steam Web API method."""

from __future__ import annotations

from observatory.adapters.base import PlatformDescriptor, SyntheticOnlyAdapter
from observatory.domain.enums import ComponentCategory, SourceKind
from observatory.domain.i18n import lt


class SteamAdapter(SyntheticOnlyAdapter):
    descriptor = PlatformDescriptor(
        id="steam",
        name="Steam",
        vendor="Valve Corporation",
        homepage_url="https://store.steampowered.com/",
        official_status_page_url=None,
        sort_order=3,
        source_kind=SourceKind.SYNTHETIC_ONLY,
        source_name="Independent synthetic HTTP checks + documented Steam Web API",
        source_url="https://api.steampowered.com/ISteamWebAPIUtil/GetServerInfo/v1/",
        source_documentation_url="https://partner.steamgames.com/doc/webapi/ISteamWebAPIUtil",
        limitations=(
            lt(
                "Valve publishes no official status page or status API: no official incidents "
                "exist for Steam.",
                "Valve non pubblica una pagina o un'API di stato ufficiale: per Steam non "
                "esistono incidenti ufficiali.",
            ),
            lt(
                "Third-party status aggregators are not used because their data cannot be "
                "verified.",
                "Gli aggregatori di stato di terze parti non vengono usati perché i loro dati "
                "non sono verificabili.",
            ),
        ),
        uncovered_categories={
            ComponentCategory.MULTIPLAYER: lt(
                "No public source covers Steam multiplayer, matchmaking or the client "
                "connection managers.",
                "Nessuna fonte pubblica copre multiplayer, matchmaking o i connection manager "
                "del client Steam.",
            ),
        },
    )
