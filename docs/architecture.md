# Architettura

Game Infrastructure Observatory è un piccolo sistema di osservabilità per PlayStation Network,
Xbox network, Steam ed Epic Games. Combina due tipi di segnale e li mantiene **separati**:

1. **Fonte ufficiale**: dati pubblicati dalla piattaforma tramite API documentate
   (oggi solo Epic Games espone una Statuspage API v2 documentata).
2. **Osservazione indipendente**: controlli sintetici HTTP eseguiti da una o più *probe*
   geolocalizzate, che misurano DNS, connessione TCP, TLS, TTFB, tempo totale ed esito.

Un motore di correlazione deterministico confronta i due segnali e produce analisi
spiegabili (sintomi, evidenze, ipotesi, confidenza, informazioni mancanti).

## Principi

- **Nessun dato inventato.** Se una fonte non esiste lo stato è `unknown`; se un dato è vecchio
  è marcato `stale` e non viene mai presentato come live.
- **Solo fonti pubbliche e documentate.** Niente API private, endpoint non documentati o
  scraping. Le pagine di stato di PlayStation e Xbox sono SPA alimentate da endpoint JSON non
  documentati: non vengono interrogate (vedi [data-sources.md](./data-sources.md)).
- **Impatto minimo sulle piattaforme.** Intervalli di 60 s, rate limit per host, nessun
  keep-alive aggressivo, lettura del body limitata, nessuna scansione di rete.
- **Attribuzione geografica corretta.** La regione di una misura deriva dalla registrazione della
  probe lato server, mai dal payload: una probe non può dichiarare una regione diversa dalla propria.
- **Correlazione ≠ causalità.** Le analisi riportano ipotesi con livello di confidenza e non
  dichiarano mai una root cause certa.

## Vista d'insieme

```mermaid
flowchart LR
  subgraph External["Fonti esterne (pubbliche)"]
    SP["status.epicgames.com<br/>Statuspage API v2"]
    PUB["Endpoint pubblici<br/>web · API documentate · pagine di login"]
  end

  subgraph Backend["Backend Python (stessa immagine)"]
    WK["Worker<br/>scheduler + probe embedded"]
    API["API FastAPI<br/>/api/v1"]
  end

  AG["Probe remote<br/>(agent, altre regioni)"]
  DB[("PostgreSQL")]
  FE["Dashboard Angular"]

  SP -->|poll 120 s| WK
  PUB -->|check 60 s| WK
  PUB -.->|check| AG
  AG -.->|HTTPS ingest + token| API
  WK --> DB
  API --> DB
  FE -->|REST, polling 30 s| API
```

### Processi

| Processo | Comando | Responsabilità |
| --- | --- | --- |
| `api` | `uvicorn observatory.api.app:create_app --factory` | REST API, ingest delle probe remote, health |
| `worker` | `python -m observatory.worker` | polling fonti ufficiali, controlli sintetici della probe embedded, analisi, rollup, retention |
| `agent` | `python -m observatory.agent` | probe remota: esegue i controlli e invia le misure all'API centrale |
| `migrate` | `alembic upgrade head` | migrazioni del database |

Il worker è un *singleton*: all'avvio acquisisce un advisory lock PostgreSQL, quindi una seconda
istanza resta in standby invece di duplicare le richieste verso le piattaforme. L'API è
stateless e scalabile orizzontalmente (il rate limit in-memory è per processo).

## Modello di stato

| Stato | Significato |
| --- | --- |
| `operational` | La fonte indica funzionamento regolare |
| `degraded` | Prestazioni ridotte o errori sporadici |
| `partial_outage` | Una parte del servizio non è disponibile |
| `major_outage` | Servizio non disponibile |
| `maintenance` | Manutenzione dichiarata dalla fonte ufficiale |
| `unknown` | Nessuna fonte o nessun dato conclusivo |

La **freschezza** (`live`, `stale`, `unavailable`) è ortogonale allo stato: uno stato `operational`
vecchio di 20 minuti viene mostrato come *ultimo stato noto* con il badge **Stale data**.

Per ogni piattaforma l'API restituisce:

- `official`: stato pubblicato dalla piattaforma (se esiste una fonte documentata);
- `observed`: stato derivato dai controlli sintetici, con regione e probe di origine;
- `effective`: stato usato nei conteggi. Precedenza alla fonte ufficiale se fresca, altrimenti
  osservazione sintetica fresca, altrimenti `unknown`. Le divergenze tra le due fonti sono
  segnalate dal motore di analisi, non nascoste.

Le **categorie** (`web`, `api`, `login`, `multiplayer`, `store`, `downloads`, `social`, …) sono
sempre valutate separatamente: un HTTP 200 sulla homepage non rende operativo il login né il
multiplayer. Una categoria senza fonte resta `unknown` con `basis = none`.

### Esiti dei controlli sintetici

`success`, `http_error`, `timeout`, `dns_error`, `connection_error`, `tls_error`,
`protocol_error`, `content_mismatch` sono **fallimenti**. `blocked` (401/403/451),
`rate_limited` (429) e `probe_error` sono **inconclusivi**: indicano che la probe è stata
bloccata o ha avuto un problema locale, non che la piattaforma sia giù. La disponibilità è
calcolata come `successi / (successi + fallimenti)` ed espone separatamente il numero di
campioni inconclusivi.

## Database

```mermaid
erDiagram
  monitoring_regions ||--o{ probes : ospita
  platforms ||--o{ components : contiene
  platforms ||--o{ health_checks : definisce
  components ||--o{ health_checks : verifica
  components ||--o{ component_status_events : storico
  platforms ||--o{ incidents : ha
  incidents ||--o{ incident_updates : aggiornamenti
  incidents }o--o{ components : coinvolge
  health_checks ||--o{ metric_measurements : produce
  probes ||--o{ metric_measurements : esegue
  monitoring_regions ||--o{ metric_measurements : localizza
  health_checks ||--o{ metric_rollups_hourly : aggrega
  platforms ||--o{ source_polls : interrogazioni
  platforms ||--o{ analysis_results : analisi
```

- Tutti i timestamp sono `timestamptz` in UTC.
- `metric_measurements` (alta frequenza) ha indici composti `(entità, measured_at)` e un indice
  BRIN su `measured_at` per le query temporali e le cancellazioni di retention.
- **Retention**: misure grezze 14 giorni, rollup orari (conteggi per esito, avg/p50/p95/max)
  365 giorni, analisi 90 giorni, storico polling 14 giorni. Tutto configurabile. Le query di
  metriche su intervalli più lunghi della retention grezza usano automaticamente i rollup.
- `job_heartbeats` registra l'ultima esecuzione di ogni job: `/api/v1/health` rileva un worker
  fermo o in errore.

## Motore di correlazione

Regole deterministiche, eseguite ogni 60 s su una finestra recente (15 min) confrontata con una
baseline (24 h). Le soglie (campioni minimi, tasso di errore, fattore di latenza) sono configurabili
con le variabili `ANALYSIS_*`; le regole sono funzioni pure di un contesto caricato con poche query
aggregate, quindi sono testabili senza database.

| Regola | Sintomo |
| --- | --- |
| `latency_regression` | latenza mediana nella finestra molto sopra la baseline |
| `error_rate_increase` | tasso di errore oltre soglia e sopra la baseline |
| `check_unavailable` | fallimenti consecutivi di un controllo |
| `multi_component` | più componenti/categorie della stessa piattaforma coinvolti |
| `official_incident` | incidenti o componenti non operativi dalla fonte ufficiale |
| `official_vs_observed` | divergenza tra fonte ufficiale e osservazione |
| `cross_platform` | anomalie contemporanee su più piattaforme (solo correlazione temporale) |
| `probe_connectivity` | tutti i target falliscono da una probe: probabile problema locale |
| `regional` | anomalia limitata ad alcune regioni (richiede ≥ 2 regioni) |
| `stale_source` | fonte ufficiale non aggiornata |

I risultati sono persistiti in `analysis_results` con un *fingerprint* stabile: un'anomalia
persistente aggiorna la stessa riga (`first_detected_at`, `last_detected_at`) e viene chiusa
(`resolved_at`) quando scompare. Testi in italiano e inglese (`LocalizedText`).

## Struttura del repository

```text
backend/
  src/observatory/
    adapters/      adapter per piattaforma (Statuspage generico, Epic, Steam, PlayStation, Xbox)
    analysis/      motore di correlazione, regole, statistiche, testi IT/EN
    api/           app FastAPI, middleware, dipendenze, router v1
    catalog/       catalogo TOML di piattaforme, componenti e controlli
    db/            modelli SQLAlchemy e sessioni
    domain/        enum e logica di stato pura
    http/          client HTTP resiliente (timeout, retry, backoff, rate limit per host)
    monitoring/    esecuzione dei controlli sintetici e classificazione degli esiti
    schemas/       schemi Pydantic delle API
    services/      ingestione, viste di stato, metriche, rollup, retention, probe
    worker/        scheduler dei job periodici
    agent/         probe remota
  migrations/      Alembic
  tests/           unit e integrazione
frontend/
  src/app/
    core/          client API, modelli, i18n, formattazione, polling
    shared/ui/     componenti riutilizzabili (badge, card, wrapper ECharts, ...)
    features/      overview, piattaforme, grafici, incidenti, analisi
    pages/         pagine instradate
docs/              architettura, fonti dati, API, operatività
```

## Decisioni principali

1. **Worker separato dall'API** con advisory lock: il polling verso terze parti non si moltiplica
   scalando l'API.
2. **asyncpg** come driver unico (anche per Alembic): compatibile con l'event loop predefinito di
   Windows, a differenza della modalità async di psycopg.
3. **Catalogo dei controlli in TOML** (`tomllib` della standard library): configurabile senza
   modificare il codice e validato con Pydantic all'avvio.
4. **Testi bilingui generati dal backend** come `{ "en": ..., "it": ... }`: le analisi storiche
   restano leggibili in entrambe le lingue senza dipendere dal client.
5. **Polling REST dal frontend** (30 s, sospeso con scheda non visibile) invece di WebSocket:
   adeguato alla frequenza dei dati e più semplice da rendere robusto.
6. **Nessuna dipendenza superflua**: logging JSON, scheduler, rate limiter e retry sono
   implementati in poche righe con la standard library.
