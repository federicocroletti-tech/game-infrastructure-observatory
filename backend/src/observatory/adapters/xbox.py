"""Xbox network: synthetic checks only (no documented machine-readable status source)."""

from __future__ import annotations

from observatory.adapters.base import PlatformDescriptor, SyntheticOnlyAdapter
from observatory.domain.enums import ComponentCategory, SourceKind
from observatory.domain.i18n import lt


class XboxAdapter(SyntheticOnlyAdapter):
    descriptor = PlatformDescriptor(
        id="xbox",
        name="Xbox network",
        vendor="Microsoft",
        homepage_url="https://www.xbox.com/",
        official_status_page_url="https://support.xbox.com/en-US/xbox-live-status",
        sort_order=2,
        source_kind=SourceKind.SYNTHETIC_ONLY,
        source_name="Independent synthetic HTTP checks",
        source_url=None,
        source_documentation_url=None,
        limitations=(
            lt(
                "The official Xbox status page is a JavaScript application backed by "
                "undocumented endpoints. They are not queried, so official Xbox incidents are "
                "not available here: check the official page.",
                "La pagina di stato ufficiale Xbox è un'applicazione JavaScript basata su "
                "endpoint non documentati. Non vengono interrogati, quindi gli incidenti "
                "ufficiali Xbox non sono disponibili qui: consulta la pagina ufficiale.",
            ),
            lt(
                "The Microsoft account sign-in page is shared by all Microsoft consumer "
                "services and is not specific to Xbox.",
                "La pagina di accesso dell'account Microsoft è condivisa da tutti i servizi "
                "consumer Microsoft e non è specifica di Xbox.",
            ),
        ),
        uncovered_categories={
            ComponentCategory.API: lt(
                "Xbox network APIs require authenticated partner access.",
                "Le API di Xbox network richiedono un accesso partner autenticato.",
            ),
            ComponentCategory.MULTIPLAYER: lt(
                "No public source covers Xbox multiplayer and matchmaking.",
                "Nessuna fonte pubblica copre multiplayer e matchmaking Xbox.",
            ),
        },
    )
