"""Bilingual texts of the correlation engine. Every sentence exists in English and in Italian."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from observatory.domain.enums import ComponentCategory, IncidentImpact
from observatory.domain.i18n import Locale, LocalizedText
from observatory.services.labels import CATEGORY_LABELS

_TEMPLATES: dict[str, dict[Locale, str]] = {
    "check_unavailable.title": {
        "en": "{check} is not responding",
        "it": "{check} non risponde",
    },
    "check_unavailable.symptom": {
        "en": "{streak} consecutive failed checks",
        "it": "{streak} controlli consecutivi falliti",
    },
    "check_unavailable.evidence": {
        "en": "{streak} consecutive failures from probe {probe} ({region})",
        "it": "{streak} fallimenti consecutivi dalla probe {probe} ({region})",
    },
    "check_unavailable.summary": {
        "en": "The check {check} failed in a row from {probes} in the last {minutes} minutes.",
        "it": "Il controllo {check} è fallito in sequenza da {probes} negli ultimi {minutes} minuti.",
    },
    "error_rate.title": {
        "en": "Error rate increase on {check}",
        "it": "Aumento degli errori su {check}",
    },
    "error_rate.summary": {
        "en": "The failure rate of {check} is above the threshold and above its baseline.",
        "it": "Il tasso di errore di {check} supera la soglia e la baseline.",
    },
    "error_rate.evidence": {
        "en": "Failure rate {value}% in the last {minutes} minutes (baseline {baseline}%) from probe {probe} ({region})",
        "it": "Tasso di errore {value}% negli ultimi {minutes} minuti (baseline {baseline}%) dalla probe {probe} ({region})",
    },
    "latency.title": {
        "en": "Latency increase on {check}",
        "it": "Aumento della latenza su {check}",
    },
    "latency.summary": {
        "en": "The median latency of {check} is well above its baseline.",
        "it": "La latenza mediana di {check} è molto superiore alla baseline.",
    },
    "latency.evidence": {
        "en": "Median {value} ms in the last {minutes} minutes (baseline {baseline} ms) from probe {probe} ({region})",
        "it": "Mediana {value} ms negli ultimi {minutes} minuti (baseline {baseline} ms) dalla probe {probe} ({region})",
    },
    "regional.title": {
        "en": "{check}: anomaly limited to {regions}",
        "it": "{check}: anomalia limitata a {regions}",
    },
    "regional.summary": {
        "en": "The problem is visible from some regions and not from others.",
        "it": "Il problema è visibile da alcune regioni e non da altre.",
    },
    "regional.evidence": {
        "en": "Anomalous from {regions}; healthy from {others}",
        "it": "Anomalo da {regions}; regolare da {others}",
    },
    "multi_component.title": {
        "en": "Several components of {platform} are affected",
        "it": "Più componenti di {platform} sono coinvolte",
    },
    "multi_component.summary": {
        "en": "Affected categories: {affected}. {scope}",
        "it": "Categorie coinvolte: {affected}. {scope}",
    },
    "scope.circumscribed": {
        "en": "The problem seems limited to {affected}. Checks for {healthy} keep responding.",
        "it": "Il problema sembra circoscritto a {affected}. I controlli di {healthy} continuano a rispondere.",
    },
    "scope.all": {
        "en": "Every category with recent data is affected.",
        "it": "Tutte le categorie con dati recenti risultano coinvolte.",
    },
    "official_incident.title": {
        "en": "Official incident: {title}",
        "it": "Incidente ufficiale: {title}",
    },
    "official_incident.summary": {
        "en": "The official source of {platform} reports: {titles}. {observed}",
        "it": "La fonte ufficiale di {platform} segnala: {titles}. {observed}",
    },
    "official_incident.evidence": {
        "en": "Official status: {title} (impact: {impact})",
        "it": "Stato ufficiale: {title} (impatto: {impact})",
    },
    "official_components.evidence": {
        "en": "Official components not operational: {categories}",
        "it": "Componenti ufficiali non operative: {categories}",
    },
    "observed.affected": {
        "en": "Synthetic checks confirm problems on {affected}.",
        "it": "I controlli sintetici confermano problemi su {affected}.",
    },
    "observed.healthy": {
        "en": "Synthetic checks look healthy: the issue may concern features the checks do not cover.",
        "it": "I controlli sintetici risultano regolari: il problema potrebbe riguardare funzioni che i controlli non coprono.",
    },
    "observed.none": {
        "en": "There is no recent synthetic data to compare with.",
        "it": "Non ci sono dati sintetici recenti per il confronto.",
    },
    "divergence.title": {
        "en": "{platform}: official status and observations disagree",
        "it": "{platform}: stato ufficiale e osservazioni discordanti",
    },
    "divergence.operational.summary": {
        "en": "The official source of {platform} reports normal operation, but checks for {affected} are failing.",
        "it": "La fonte ufficiale di {platform} segnala funzionamento regolare, ma i controlli su {affected} falliscono.",
    },
    "divergence.incident.summary": {
        "en": "An official incident is active for {platform}, but synthetic checks look healthy.",
        "it": "Per {platform} è attivo un incidente ufficiale, ma i controlli sintetici risultano regolari.",
    },
    "divergence.missing.lag": {
        "en": "The official source may not have published the problem yet, or it may concern a service the checks do not monitor.",
        "it": "La fonte ufficiale potrebbe non aver ancora pubblicato il problema, oppure riguardare un servizio che i controlli non monitorano.",
    },
    "divergence.missing.coverage": {
        "en": "The synthetic checks may not cover the affected feature.",
        "it": "I controlli sintetici potrebbero non coprire la funzione interessata.",
    },
    "probe.title": {
        "en": "Probe {probe}: failures on every platform",
        "it": "Probe {probe}: errori su tutte le piattaforme",
    },
    "probe.summary": {
        "en": "Every target of {platforms} fails from this probe with network errors. This points to a local connectivity problem rather than a platform outage.",
        "it": "Tutti i target di {platforms} falliscono da questa probe con errori di rete. Il problema è probabilmente locale e non un'interruzione delle piattaforme.",
    },
    "probe.cause.local": {
        "en": "Internet connection, DNS resolver or firewall of the probe",
        "it": "Connessione internet, resolver DNS o firewall della probe",
    },
    "probe.missing.other_network": {
        "en": "Verify from a probe on another network: without it, a general outage cannot be ruled out.",
        "it": "Verificare da una probe su un'altra rete: senza, non si può escludere un'interruzione generale.",
    },
    "tls.title": {
        "en": "Probe {probe}: untrusted TLS certificates",
        "it": "Probe {probe}: certificati TLS non attendibili",
    },
    "tls.summary": {
        "en": "Several checks on different hosts receive certificates the probe does not trust. The results are inconclusive and are not attributed to the platforms.",
        "it": "Più controlli su host diversi ricevono certificati che la probe non considera attendibili. Gli esiti sono inconcludenti e non vengono attribuiti alle piattaforme.",
    },
    "tls.evidence": {
        "en": "Untrusted certificate from {checks}",
        "it": "Certificato non attendibile da {checks}",
    },
    "tls.cause.inspection": {
        "en": "TLS inspection by a corporate proxy, antivirus or VPN that replaces the certificate",
        "it": "Ispezione TLS di un proxy aziendale, antivirus o VPN che sostituisce il certificato",
    },
    "tls.cause.roots": {
        "en": "Outdated root certificate store on the probe host",
        "it": "Archivio dei certificati radice obsoleto sulla macchina della probe",
    },
    "tls.cause.interception": {
        "en": "Interception of the traffic (rare; needs verification)",
        "it": "Intercettazione del traffico (caso raro, da verificare)",
    },
    "tls.missing": {
        "en": "Run the checks from a network without TLS inspection, or set HTTP_TLS_TRUST_STORE, before drawing conclusions on the platforms.",
        "it": "Eseguire i controlli da una rete senza ispezione TLS, oppure impostare HTTP_TLS_TRUST_STORE, prima di trarre conclusioni sulle piattaforme.",
    },
    "stale.title": {
        "en": "Official source not updating: {platform}",
        "it": "Fonte ufficiale non aggiornata: {platform}",
    },
    "stale.summary": {
        "en": "The last successful update was at {when}: the official status shown may be outdated.",
        "it": "L'ultimo aggiornamento riuscito risale a {when}: lo stato ufficiale mostrato potrebbe essere superato.",
    },
    "stale.never": {
        "en": "No official update has succeeded yet: the official status is unknown.",
        "it": "Nessun aggiornamento ufficiale è ancora riuscito: lo stato ufficiale è sconosciuto.",
    },
    "stale.evidence": {
        "en": "Last poll error: {error}",
        "it": "Ultimo errore di polling: {error}",
    },
    "cross.title": {
        "en": "Simultaneous anomalies on {platforms}",
        "it": "Anomalie contemporanee su {platforms}",
    },
    "cross.summary": {
        "en": "Anomalies appear in the same time window on several platforms.",
        "it": "Anomalie compaiono nella stessa finestra temporale su più piattaforme.",
    },
    "correlation.note": {
        "en": "Temporal correlation only: it does not establish a common cause, and independent causes are possible.",
        "it": "Sola correlazione temporale: non stabilisce una causa comune, e sono possibili cause indipendenti.",
    },
    "observed.check": {
        "en": "{check} is failing from {probes}",
        "it": "{check} fallisce dalle probe {probes}",
    },
    "official_components.title": {
        "en": "Official components not operational on {platform}",
        "it": "Componenti ufficiali non operative su {platform}",
    },
    "official_components.summary": {
        "en": "The official source of {platform} reports degraded components in {categories}. {observed}",
        "it": "La fonte ufficiale di {platform} segnala componenti degradate in {categories}. {observed}",
    },
    "gap.single_region": {
        "en": "Only one region is monitored: a regional problem cannot be told apart from a global one.",
        "it": "È monitorata una sola regione: un problema regionale non può essere distinto da uno globale.",
    },
    "gap.synthetic_only": {
        "en": "The platform has no official source: the judgement relies on synthetic checks alone.",
        "it": "La piattaforma non ha una fonte ufficiale: il giudizio si basa solo sui controlli sintetici.",
    },
    "gap.baseline": {
        "en": "Too few samples in the baseline: the comparison with the past is not reliable.",
        "it": "Campioni insufficienti nella baseline: il confronto con il passato non è affidabile.",
    },
    "cause.platform_side": {
        "en": "Outage or error on the platform endpoint",
        "it": "Interruzione o errore lato piattaforma sull'endpoint",
    },
    "cause.partial_path": {
        "en": "Connectivity problem between this probe and the platform",
        "it": "Problema di connettività tra questa probe e la piattaforma",
    },
    "cause.regional": {
        "en": "Regional routing or CDN problem on the platform side",
        "it": "Problema di instradamento o CDN regionale lato piattaforma",
    },
    "cause.regression": {
        "en": "Regression on the platform side or abnormal load on the endpoint",
        "it": "Regressione lato piattaforma o carico anomalo sull'endpoint",
    },
    "cause.slow_path": {
        "en": "Congestion or slower routing toward the platform",
        "it": "Congestione o instradamento più lento verso la piattaforma",
    },
}

_IMPACT_LABELS: dict[IncidentImpact, LocalizedText] = {
    IncidentImpact.NONE: {"en": "none", "it": "nessuno"},
    IncidentImpact.MINOR: {"en": "minor", "it": "minore"},
    IncidentImpact.MAJOR: {"en": "major", "it": "maggiore"},
    IncidentImpact.CRITICAL: {"en": "critical", "it": "critico"},
    IncidentImpact.UNKNOWN: {"en": "unknown", "it": "sconosciuto"},
}


def render(key: str, **values: Any) -> LocalizedText:
    """Build a bilingual text from a template key. Values are strings, numbers or LocalizedText."""
    return _both(lambda locale: _fill(key, locale, values))


def _both(build: Callable[[Locale], str]) -> LocalizedText:
    return {"en": build("en"), "it": build("it")}


def _fill(key: str, locale: Locale, values: dict[str, Any]) -> str:
    resolved = {
        name: value[locale] if isinstance(value, dict) else value for name, value in values.items()
    }
    return _TEMPLATES[key][locale].format(**resolved)


def listing(items: Iterable[LocalizedText]) -> LocalizedText:
    """Join texts with commas and a final conjunction, in each language."""
    parts = list(items)
    return _both(lambda locale: _join([part[locale] for part in parts], locale))


def categories(values: Iterable[ComponentCategory]) -> LocalizedText:
    return listing(CATEGORY_LABELS[value] for value in sorted(values, key=lambda c: c.value))


def impact_label(impact: IncidentImpact) -> LocalizedText:
    return _IMPACT_LABELS[impact]


def _join(parts: Sequence[str], locale: Locale) -> str:
    if len(parts) < 2:
        return parts[0] if parts else ""
    conjunction = " e " if locale == "it" else " and "
    return ", ".join(parts[:-1]) + conjunction + parts[-1]
