"""Human-readable labels for identifiers used in API payloads."""

from __future__ import annotations

from observatory.domain.enums import ComponentCategory
from observatory.domain.i18n import LocalizedText, lt

CATEGORY_LABELS: dict[ComponentCategory, LocalizedText] = {
    ComponentCategory.WEB: lt("Website", "Sito web"),
    ComponentCategory.API: lt("API", "API"),
    ComponentCategory.LOGIN: lt("Login", "Accesso"),
    ComponentCategory.MULTIPLAYER: lt("Multiplayer", "Multiplayer"),
    ComponentCategory.STORE: lt("Store", "Store"),
    ComponentCategory.DOWNLOADS: lt("Downloads", "Download"),
    ComponentCategory.SOCIAL: lt("Social", "Social"),
    ComponentCategory.PAYMENTS: lt("Payments", "Pagamenti"),
    ComponentCategory.STATUS_PAGE: lt("Status page", "Pagina di stato"),
    ComponentCategory.OTHER: lt("Other", "Altro"),
}
