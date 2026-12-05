# Operatività

## Processi

| Processo | Comando | Ruolo |
| --- | --- | --- |
| `postgres` | immagine ufficiale PostgreSQL 18 | Dati, misure, rollup, finding |
| `migrate` | `alembic upgrade head` | Eseguito una volta prima di API e worker |
| `api` | `uvicorn observatory.api.app:create_app --factory` | API REST v1; nessuna chiamata verso le piattaforme |
| `worker` | `python -m observatory.worker` | Fonti ufficiali, controlli sintetici della probe locale, motore di analisi, rollup, retention |
| `frontend` | nginx con la build Angular | Interfaccia e inoltro di `/api` verso `api` |
| `agent` (profilo opzionale) | `python -m observatory.agent` | Probe remota in un'altra rete |

Il worker è singleton: un advisory lock di PostgreSQL impedisce due worker attivi contemporaneamente.

## Job del worker

| Job | Cadenza | Funzione |
| --- | --- | --- |
| `official:<piattaforma>` | `OFFICIAL_POLL_INTERVAL_SECONDS` (120 s) | Lettura della fonte ufficiale, se esiste |
| `synthetic:<controllo>` | `SYNTHETIC_INTERVAL_SECONDS` (60 s), avvii distribuiti | Esecuzione di un controllo sintetico |
| `analysis` | `ANALYSIS_INTERVAL_SECONDS` (60 s) | Motore di correlazione su finestra di 15 minuti contro baseline di 24 ore |
| `rollup` | `ROLLUP_INTERVAL_SECONDS` (300 s) | Aggregati orari per controllo e probe; ricalcola le ultime 3 ore per i dati in ritardo |
| `retention` | `RETENTION_INTERVAL_SECONDS` (3600 s) | Cancellazione a lotti dei dati scaduti |

Ogni esecuzione è registrata in `job_heartbeats`. `GET /api/v1/health` segnala `overdue` un job senza
successi da più di tre intervalli (e comunque da più di 3 minuti), e imposta lo stato `degraded` o
`down` del worker di conseguenza.

## Retention

| Dato | Default | Variabile |
| --- | --- | --- |
| Misure grezze | 14 giorni | `RAW_RETENTION_DAYS` |
| Rollup orari | 365 giorni | `ROLLUP_RETENTION_DAYS` |
| Finding risolti | 90 giorni dalla risoluzione | `ANALYSIS_RETENTION_DAYS` |
| Storico dei polling delle fonti ufficiali | 14 giorni | `SOURCE_POLL_RETENTION_DAYS` |

I finding attivi non vengono mai cancellati. Ogni lotto di cancellazione (5000 righe) è una
transazione a sé, per non trattenere lock lunghi.

## Aggiungere una probe remota

1. Registrare la probe con il token admin. La regione è fissata qui e non può essere cambiata dalla probe:

   ```powershell
   Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/admin/probes `
     -Headers @{ Authorization = "Bearer $env:ADMIN_API_TOKEN" } `
     -ContentType application/json `
     -Body '{"id": "remote-na-1", "region_id": "north-america", "name": "Remote North America"}'
   ```

   La risposta contiene il token, mostrato una sola volta.
2. Sulla macchina remota, impostare `AGENT_API_URL` e `AGENT_TOKEN` nel file `.env`, poi:
   `docker compose --profile agent up -d agent`.
3. Verificare con `GET /api/v1/regions`: la regione passa da `no_active_probe` ad `active`.
4. Per disattivare la probe: `PATCH /api/v1/admin/probes/{id}` con `{"enabled": false}`.
   Per cambiare token: `POST /api/v1/admin/probes/{id}/rotate-token`; il vecchio token smette di funzionare.

Le regioni disponibili (`europe`, `north-america`, `asia`, `south-america`) sono dati di riferimento
della migrazione iniziale. Una regione senza probe attiva non viene mai mostrata come copertura.

## Problemi frequenti

| Sintomo | Causa probabile | Azione |
| --- | --- | --- |
| `503 database_unavailable` | PostgreSQL non raggiungibile o non migrato | Verificare `postgres`, poi `alembic upgrade head` |
| `worker.status = not_started` | Il worker non è mai partito | Controllare i log del servizio `worker` |
| Job con `overdue: true` | Errore ripetuto o worker bloccato | Leggere `last_error` in `/api/v1/health` e i log `job_failed` |
| Finding `tls_inspection` | La rete della probe ispeziona il TLS (proxy, antivirus, VPN) | Eseguire la probe da una rete senza ispezione, oppure `HTTP_TLS_TRUST_STORE=system` (le misure passano dal proxy) |
| Finding `probe_connectivity` | Problema di rete locale della probe | Verificare la connettività della probe; i finding delle piattaforme sono sospesi per quella probe |
| Finding `stale_source` | La fonte ufficiale non risponde da oltre `OFFICIAL_STALE_AFTER_SECONDS` | Controllare `last_poll_error` nella piattaforma; lo stato mostrato è marcato `stale` |
| `429 rate_limited` | Client che supera `API_RATE_LIMIT_PER_MINUTE` | Rispettare `Retry-After`; dietro nginx il limite è per IP del client inoltrato |

## Backup

Il database è l'unica fonte di stato. Il backup non è automatizzato dal progetto. Con il servizio del
compose, il dump va scritto dentro il contenitore e poi copiato (evita la conversione di codifica del
redirect di PowerShell su un file binario):

```powershell
docker compose exec postgres pg_dump -U observatory -d observatory -Fc -f /tmp/observatory.dump
docker compose cp postgres:/tmp/observatory.dump ./observatory.dump
```

