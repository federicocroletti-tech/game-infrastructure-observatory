# Game Infrastructure Observatory

Osservatorio indipendente della raggiungibilità di **PlayStation Network, Xbox Network, Steam ed Epic Games**.
Combina lo stato pubblicato dalle piattaforme con controlli sintetici eseguiti dall'esterno e spiega i
sintomi con un motore di correlazione deterministico.

## Cosa mostra

- **Stato ufficiale**, dove esiste una fonte documentata (oggi Epic Games, Statuspage v2).
- **Controlli sintetici**: 13 controlli HTTP su siti, login, store, API pubbliche e pagine di stato, con
  tempi di DNS, TCP, TLS e primo byte. Li esegue una probe in Europa e, se registrate, probe remote in altre regioni.
- **Analisi**: sintomi, evidenze, cause possibili con livello di confidenza e informazioni mancanti.
  Non dichiara mai una causa certa: correlazione non significa causalità.
- **Dashboard** in italiano e inglese, con distinzione tra operativo, degradato, interruzione, stato
  sconosciuto e dato non aggiornato.

## Principi

- Solo API pubbliche e documentate: nessuno scraping e nessun endpoint privato.
- Nessun dato inventato: una fonte assente diventa `unknown` con il motivo; un dato vecchio è marcato `stale`.
- Stato ufficiale e osservato restano separati e vengono confrontati esplicitamente.
- Un esito inconcludente (certificato non attendibile, richiesta bloccata, limite di frequenza) non è un guasto.

Fonti, limiti e motivazioni: [docs/data-sources.md](docs/data-sources.md).

## Architettura

| Componente | Ruolo |
| --- | --- |
| `backend/` API | FastAPI: API REST v1, nessuna chiamata verso le piattaforme |
| `backend/` worker | Fonti ufficiali, controlli sintetici, motore di analisi, rollup e retention |
| `backend/` agent | Probe remota opzionale, in un'altra rete |
| `frontend/` | Applicazione Angular con dashboard, piattaforme, incidenti, analisi e fonti |
| PostgreSQL | Misure, rollup, incidenti, finding e storico dei polling |

Design completo: [docs/architecture.md](docs/architecture.md).

## Avvio con Docker

Richiede Docker con il plugin Compose.

```powershell
Copy-Item .env.example .env
# Modificare POSTGRES_PASSWORD in .env, poi:
docker compose up -d --build
```

- Interfaccia: <http://127.0.0.1:8080>
- API e documentazione interattiva: <http://127.0.0.1:8000/api/docs>

Le porte sono legate a `127.0.0.1`. Per una probe remota: `docker compose --profile agent up -d agent`
(vedi [docs/operations.md](docs/operations.md)).

## Sviluppo senza Docker

Requisiti: [uv](https://docs.astral.sh/uv/) (installa Python 3.14), PostgreSQL 16 o superiore, Node.js 22.

Backend, da `backend/`:

```powershell
uv sync
$env:DATABASE_URL = 'postgresql://postgres@127.0.0.1:5432/observatory'
uv run alembic upgrade head
uv run python -m observatory.worker            # raccolta dati, ciclo continuo
uv run uvicorn observatory.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Le impostazioni si leggono dalle variabili d'ambiente o da un file `.env` nella cartella di lavoro;
l'elenco completo è in [.env.example](.env.example).

## Test e qualità

Backend, da `backend/`:

```powershell
uv run ruff format --check src tests migrations
uv run ruff check src tests migrations
uv run mypy
$env:TEST_DATABASE_URL = 'postgresql://postgres@127.0.0.1:5432/observatory_test'
uv run pytest
```

Senza `TEST_DATABASE_URL` i test che usano il database vengono saltati. Nessun test effettua chiamate di rete reali.

## Rete con ispezione TLS

Su alcune reti aziendali il traffico HTTPS viene ispezionato: Steam e alcuni host Microsoft presentano
certificati non attendibili per la probe. Il sistema li classifica come esiti **inconcludenti**
(non come guasti) e segnala il finding `tls_inspection`. Con `HTTP_TLS_TRUST_STORE=system` si usa
l'archivio certificati del sistema operativo; in quel caso le misure passano dal proxy aziendale.

## Documentazione

- [Architettura](docs/architecture.md)
- [Fonti dati e limiti](docs/data-sources.md)
- [API REST v1](docs/api.md)
- [Operatività](docs/operations.md)

## Licenza

Tutti i diritti riservati. Vedi [LICENSE](LICENSE).
