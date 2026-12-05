# Pubblicazione gratuita: Vercel + Neon + GitHub Actions

Questa guida descrive il demo pubblico. Usa solo piani gratuiti, che impongono compromessi
dichiarati qui sotto. In locale e con Docker il progetto continua a funzionare con il worker
continuo e i controlli ogni 60 secondi.

## Topologia

| Componente | Servizio | Ruolo |
| --- | --- | --- |
| Frontend + API | Vercel, funzione Python in `fra1` (Francoforte) | `backend/index.py` espone FastAPI, che serve anche la build Angular tramite `app.frontend()` |
| Controlli sintetici | La stessa funzione Vercel | `POST /api/v1/internal/collect` esegue un ciclo di controlli, protetto da `COLLECT_TOKEN` |
| Scheduler | GitHub Actions, [`collect.yml`](../.github/workflows/collect.yml) | Ogni 20 minuti chiama l'endpoint di raccolta, poi esegue migrazioni, fonti ufficiali, rollup, analisi e retention |
| Database | Neon Free, `aws-eu-central-1` | PostgreSQL gestito |

### Perché questa forma

- Sul piano Hobby di Vercel i cron girano al massimo una volta al giorno e le funzioni non
  restano attive: il worker continuo non può girare su Vercel.
- GitHub Actions è gratuito per i repository pubblici e fa da scheduler. La frequenza è
  *best effort*: GitHub può ritardare o saltare esecuzioni programmate e disattiva le
  pianificazioni dopo 60 giorni senza attività sul repository.
- Un ciclo ogni 20 minuti tiene il database Neon (100 CU-ore al mese per progetto, sospensione
  dopo 5 minuti di inattività) e la CPU attiva di Vercel (4 ore al mese) entro le quote gratuite.
  Superate le quote, i servizi vengono sospesi fino al periodo successivo, senza addebiti.

### Attribuzione geografica

La probe del demo è `vercel-fra1`, registrata nella regione `europe`. A ogni ciclo l'endpoint
confronta `PROBE_REGION` con la regione reale della funzione (`VERCEL_REGION`). Se non
corrispondono, o se la regione non è verificabile, il ciclo viene rifiutato con `409`: le misure
non vengono mai attribuite a una regione diversa da quella di raccolta.

## Variabili d'ambiente

Vercel, ambiente *Production*:

| Variabile | Valore |
| --- | --- |
| `DATABASE_URL` | stringa di connessione Neon **diretta** (non pooled), con `sslmode=require` |
| `COLLECT_TOKEN` | token casuale lungo, uguale al secret GitHub omonimo |
| `PROBE_ID` / `PROBE_NAME` / `PROBE_REGION` | `vercel-fra1` / `Vercel Functions fra1 (Frankfurt)` / `europe` |
| `SYNTHETIC_INTERVAL_SECONDS` | `1200` |
| `SYNTHETIC_STALE_AFTER_SECONDS`, `OFFICIAL_STALE_AFTER_SECONDS` | `2700` |
| `OFFICIAL_POLL_INTERVAL_SECONDS`, `ANALYSIS_INTERVAL_SECONDS` | `1200` |
| `ANALYSIS_WINDOW_MINUTES` | `60` |
| `SYNTHETIC_MAX_BODY_BYTES` | `65536` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `2` / `2` |
| `LOG_FORMAT` | `json` |

I valori di frequenza e freschezza devono coincidere con quelli dichiarati in `collect.yml`.

GitHub, impostazioni del repository:

| Tipo | Nome | Valore |
| --- | --- | --- |
| Secret | `DATABASE_URL` | come su Vercel |
| Secret | `COLLECT_TOKEN` | come su Vercel |
| Variable | `COLLECT_URL` | `https://<dominio-vercel>/api/v1/internal/collect` |

I segreti non vanno mai scritti in file versionati né stampati nei log.

## Procedura

1. **Neon**: creare un progetto in `aws-eu-central-1` e limitare il compute a 0,25 CU.
2. **Schema**: con `DATABASE_URL` impostata, eseguire da `backend/` `uv run alembic upgrade head`.
   Il workflow `collect.yml` riapplica le migrazioni a ogni esecuzione.
3. **Vercel**: creare il progetto con preset *FastAPI*, Node.js 22, *Root Directory* `backend`
   e l'opzione *Include files outside the root directory in the Build Step* attiva. La build
   esegue `scripts/build_frontend.py` (dichiarato in `pyproject.toml`).
4. Impostare le variabili d'ambiente e pubblicare dalla radice del repository con
   `vercel deploy --prod --regions fra1`. Il flag è necessario per il deploy via CLI: nella
   verifica iniziale `backend/vercel.json` non ha imposto la regione alla funzione.
   `.vercelignore` esclude dipendenze, cache e documentazione. Il repository non è collegato
   automaticamente a Vercel: dopo modifiche applicative occorre ripetere il deploy.
5. **GitHub**: impostare i due secret e, per ultima, la variable `COLLECT_URL` (finché manca, il job
   pianificato viene saltato invece di fallire), poi avviare `collect.yml` con *Run workflow*
   e controllare che la risposta della raccolta riporti `"runtime_region": "fra1"`.

## Limiti del demo

- **Frequenza:** un campione circa ogni 20 minuti, non ogni 60 secondi. I grafici hanno una
  risoluzione più bassa e i dati più vecchi di 45 minuti sono mostrati come non aggiornati.
- **Rate limit:** su Vercel il limite per client si applica per istanza della funzione.
- **Una sola regione:** finché non si registrano altre probe, il confronto geografico mostra solo
  l'Europa. Le altre regioni risultano senza probe attiva, mai simulate.

## Privacy

L'applicazione non usa cookie, tracker o font e script di terze parti. I log applicativi non
registrano gli indirizzi IP (`LOG_CLIENT_IP=false`). I fornitori di hosting (Vercel, Neon,
GitHub) trattano i dati tecnici di connessione per erogare i loro servizi, secondo le rispettive
informative. Queste verifiche tecniche non sono una valutazione legale.

## Rimozione

Eliminare il progetto Vercel e il progetto Neon, disattivare `collect.yml` e cancellare secret e
variable del repository.
