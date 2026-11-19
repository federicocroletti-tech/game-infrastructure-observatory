"""PlayStation Network: synthetic checks only (no documented machine-readable status source)."""

from __future__ import annotations

from observatory.adapters.base import PlatformDescriptor, SyntheticOnlyAdapter
from observatory.domain.enums import ComponentCategory, SourceKind
from observatory.domain.i18n import lt


class PlayStationAdapter(SyntheticOnlyAdapter):
    descriptor = PlatformDescriptor(
        id="playstation",
        name="PlayStation Network",
        vendor="Sony Interactive Entertainment",
        homepage_url="https://www.playstation.com/",
        official_status_page_url="https://status.playstation.com/",
        sort_order=1,
        source_kind=SourceKind.SYNTHETIC_ONLY,
        source_name="Independent synthetic HTTP checks",
        source_url=None,
        source_documentation_url=None,
        limitations=(
            lt(
                "status.playstation.com publishes official per-country statuses only through a "
                "JavaScript application backed by undocumented endpoints. They are not queried, "
                "so official PSN incidents are not available here: check the official page.",
                "status.playstation.com pubblica gli stati ufficiali per paese solo tramite "
                "un'applicazione JavaScript basata su endpoint non documentati. Non vengono "
                "interrogati, quindi gli incidenti ufficiali PSN non sono disponibili qui: "
                "consulta la pagina ufficiale.",
            ),
            lt(
                "Status is inferred from public web pages; console online services are not "
                "directly observable.",
                "Lo stato è dedotto da pagine web pubbliche; i servizi online delle console "
                "non sono osservabili direttamente.",
            ),
        ),
        uncovered_categories={
            ComponentCategory.API: lt(
                "Sony does not offer a documented public PSN API.",
                "Sony non offre un'API PSN pubblica e documentata.",
            ),
            ComponentCategory.MULTIPLAYER: lt(
                "No public source covers PSN multiplayer and matchmaking.",
                "Nessuna fonte pubblica copre multiplayer e matchmaking PSN.",
            ),
        },
    )
