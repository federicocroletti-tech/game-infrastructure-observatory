"""Epic Games: official Statuspage v2 API (https://status.epicgames.com/api)."""

from __future__ import annotations

from observatory.adapters.base import CategoryRule, PlatformDescriptor
from observatory.adapters.statuspage import StatuspageAdapter
from observatory.domain.enums import ComponentCategory, SourceKind
from observatory.domain.i18n import lt

# Derived from the component names published by Epic (first match wins). The mapping is this
# project's interpretation and is declared as a limitation.
EPIC_CATEGORY_RULES: tuple[CategoryRule, ...] = (
    CategoryRule(ComponentCategory.LOGIN, name=r"\blogin\b|authentication|sign[ -]?in"),
    CategoryRule(ComponentCategory.DOWNLOADS, name=r"download|install"),
    CategoryRule(ComponentCategory.PAYMENTS, name=r"purchas|refund|wallet|ecommerce|payment"),
    CategoryRule(
        ComponentCategory.MULTIPLAYER,
        name=r"matchmaking|game services|lobbies|sessions|peer-to-peer|anti-cheat|^playing$",
    ),
    CategoryRule(
        ComponentCategory.SOCIAL,
        name=r"friends|parties|voice|chat|presence|forums|social overlay|invites",
    ),
    CategoryRule(
        ComponentCategory.STORE,
        name=r"store browsing|item shop|marketplace|^fab$|game details|crew",
    ),
    CategoryRule(ComponentCategory.WEB, name=r"website|portal"),
    CategoryRule(ComponentCategory.API, group=r"^epic online services$"),
)


class EpicGamesAdapter(StatuspageAdapter):
    base_url = "https://status.epicgames.com"
    category_rules = EPIC_CATEGORY_RULES
    descriptor = PlatformDescriptor(
        id="epic-games",
        name="Epic Games",
        vendor="Epic Games, Inc.",
        homepage_url="https://www.epicgames.com/",
        official_status_page_url="https://status.epicgames.com/",
        sort_order=4,
        source_kind=SourceKind.STATUSPAGE_API,
        source_name="Epic Games Public Status API (Atlassian Statuspage v2)",
        source_url="https://status.epicgames.com/api/v2/summary.json",
        source_documentation_url="https://status.epicgames.com/api",
        limitations=(
            lt(
                "Official statuses are published by Epic Games and can lag behind real "
                "incidents; independent synthetic checks are shown alongside them.",
                "Gli stati ufficiali sono pubblicati da Epic Games e possono essere in ritardo "
                "rispetto agli incidenti reali; i controlli sintetici indipendenti sono "
                "mostrati accanto.",
            ),
            lt(
                "The component-to-category mapping (login, multiplayer, ...) is inferred by "
                "this project from component names.",
                "La mappatura componente-categoria (login, multiplayer, ...) è dedotta da "
                "questo progetto dai nomi dei componenti.",
            ),
            lt(
                "The incident history endpoint returns only the 50 most recent incidents.",
                "L'endpoint dello storico restituisce solo i 50 incidenti più recenti.",
            ),
        ),
    )
