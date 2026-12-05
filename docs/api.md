# API REST v1

Base URL: `/api/v1` (documentazione interattiva su `/api/docs` quando l'API è in esecuzione).

## Convenzioni

- Tutti i timestamp sono ISO 8601 in UTC.
- Ogni risposta include `X-Request-ID`; lo stesso identificatore compare nei log e negli errori.
- Errori in forma uniforme: `{"error": {"code", "message", "request_id", "details?"}}`.
  - `503 database_unavailable`: database non raggiungibile.
  - `429 rate_limited`: superato `API_RATE_LIMIT_PER_MINUTE`; l'header `Retry-After` indica quando riprovare.
  - `403 admin_api_disabled`: `ADMIN_API_TOKEN` non configurato.
- Stato e freschezza: ogni lettura riporta `status`, `freshness` (`live`, `stale`, `unavailable`), `basis` (`official`, `synthetic`, `none`), `checked_at` e `age_seconds`. Un dato `stale` non va mai presentato come attuale.

## Lettura (pubblica)

| Metodo | Percorso | Contenuto |
| --- | --- | --- |
| GET | `/overview` | Contatori per stato, incidenti attivi, manutenzioni, finding attivi, piattaforme |
| GET | `/platforms` | Piattaforme con stato ufficiale, osservato ed effettivo, categorie, conteggi componenti |
| GET | `/platforms/{id}` | Dettaglio piattaforma e componenti che richiedono attenzione |
| GET | `/platforms/{id}/components` | Componenti e controlli sintetici; filtri `category`, `source`, `status`; paginazione `limit`, `offset` |
| GET | `/incidents` | Incidenti ufficiali e rilevati; filtri `state=active\|upcoming\|resolved\|all`, `platform_id`, `source`, `kind`, `from`, `to` |
| GET | `/incidents/{id}` | Incidente con aggiornamenti |
| GET | `/metrics/latency` | Serie temporali di latenza (`avg`, `p50`, `p95`, `max`) |
| GET | `/metrics/availability` | Disponibilità per bucket, escluse le misure inconcludenti |
| GET | `/metrics/errors` | Conteggi di errore per esito |
| GET | `/regions` | Regioni, probe attive e copertura (`active` o `no_active_probe`) |
| GET | `/analysis` | Finding del motore di correlazione; filtri `state`, `platform_id`, `severity` |
| GET | `/analysis/{id}` | Singolo finding con evidenze, cause possibili e informazioni mancanti |
| GET | `/health` | Stato del database, del worker e dei singoli job (`overdue`) |
| GET | `/health/live` | Liveness senza dipendenze |

Parametri delle metriche: `from`, `to`, `group_by=platform|check|category|region|probe`, `bucket_seconds` (minimo 3600 oltre la retention grezza), `platform_id`, `check_id`, `category`, `region_id`, `probe_id`. La risposta indica in `meta.source` se i dati vengono dalle misure grezze (`raw`) o dai rollup orari (`hourly_rollup`, con percentili approssimati).

## Probe remote (token della probe)

Header: `Authorization: Bearer <AGENT_TOKEN>`.

| Metodo | Percorso | Contenuto |
| --- | --- | --- |
| GET | `/probes/me` | Identità della probe e regione assegnata |
| GET | `/probes/checks` | Controlli che la probe deve eseguire |
| POST | `/probes/measurements` | Invio di un lotto di misure (1–500); campo `region` non ammesso (`422`) |

La regione è sempre quella registrata per la probe: il payload non può modificarla.

## Amministrazione (token admin)

Header: `Authorization: Bearer <ADMIN_API_TOKEN>`.

| Metodo | Percorso | Contenuto |
| --- | --- | --- |
| GET | `/admin/probes` | Elenco delle probe remote |
| POST | `/admin/probes` | Registra una probe: `{"id", "region_id", "name"}`. Risponde con il token, mostrato una sola volta |
| POST | `/admin/probes/{id}/rotate-token` | Genera un nuovo token e invalida il precedente |
| PATCH | `/admin/probes/{id}` | `{"enabled": false}` per disattivare una probe |
