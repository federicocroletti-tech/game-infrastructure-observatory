# Fonti dati e limiti

L'osservatorio combina due segnali indipendenti: lo **stato ufficiale** pubblicato dalle piattaforme
e **controlli sintetici** eseguiti dall'esterno. Restano sempre separati; l'API calcola uno stato
"effettivo" solo come sintesi esplicita di entrambi.

## Quadro per piattaforma

| Piattaforma | Stato ufficiale | Controlli sintetici | Limiti dichiarati |
| --- | --- | --- | --- |
| **Epic Games** | Statuspage v2 documentata (`/api/v2/summary.json`, `incidents.json`, `scheduled-maintenances.json`) | `epic-games.web`, `epic-games.login` | Le categorie (web, login, multiplayer…) derivano da regole sui nomi dei componenti: è un'interpretazione dichiarata. |
| **PlayStation Network** | Nessuna: la pagina di stato è un'applicazione a pagina singola che usa endpoint non documentati, quindi non vengono usati | `playstation.web`, `playstation.store`, `playstation.login`, `playstation.status-page` | Nessuno stato ufficiale. Il controllo della pagina di stato verifica solo la raggiungibilità. |
| **Xbox Network** | Nessuna, per la stessa ragione (pagina di stato a pagina singola) | `xbox.web`, `xbox.login`, `xbox.status-page` | Nessuno stato ufficiale. Il login è verificato separatamente dalla pagina web. |
| **Steam** | Nessuna. La Steam Web API `ISteamWebAPIUtil/GetServerInfo` è documentata e senza chiave, ma non fornisce uno stato dei servizi | `steam.store`, `steam.web-api`, `steam.login`, `steam.community` | Solo osservazione sintetica: le categorie senza fonte restano `unknown` con il motivo indicato. |

I tredici controlli sono definiti in [default.toml](../backend/src/observatory/catalog/default.toml),
con il verbo che ciascuno verifica e i suoi limiti. Il catalogo si modifica senza toccare il codice.

## Come leggere gli esiti

- **Ufficiale**: stato pubblicato dalla fonte, con l'età dell'ultimo aggiornamento riuscito.
- **Osservato**: esito dei controlli sintetici, con la regione e la probe che li hanno eseguiti.
- **Effettivo**: il dato ufficiale se è attuale; altrimenti l'osservato attuale; altrimenti l'ultimo
  dato noto, marcato `stale`. Senza dati, `unknown`: mai `operational` per assenza di informazioni.
- **Esiti inconcludenti**: `blocked` (401, 403, 451), `rate_limited` (429), `untrusted_certificate`
  e `probe_error`. Indicano un problema della probe (blocco, limite di frequenza, certificato non
  considerato attendibile, errore locale), non un'interruzione della piattaforma. Non entrano nella
  disponibilità e non vengono conteggiati come guasti.

## Geografia

Ogni misura è attribuita alla regione registrata per la probe che l'ha eseguita. Il progetto
dichiara solo le regioni in cui esiste una probe attiva: nessuna regione viene simulata. La probe
locale è in Europa (`PROBE_REGION=europe`); le altre regioni diventano operative solo con una probe
remota registrata lì (vedi [operations.md](./operations.md)).

## Rispetto delle piattaforme

- Solo richieste HTTP pubbliche, con identificativo di client dichiarato (`USER_AGENT`).
- Un controllo ogni 60 secondi, avvii distribuiti nel tempo, al massimo 2 secondi tra due richieste
  verso lo stesso host, lettura del corpo limitata a 256 KB, nessun retry sui controlli sintetici
  per default.
- Nessuna API privata, nessun endpoint non documentato, nessuno scraping di pagine.
