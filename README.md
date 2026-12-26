# Scraporithm · v0.3.0

Due robot programmati in Python si affrontano in un’arena platform 2D. Apri l’officina come ospite, modifica il programma e avvia un allenamento. Per una partita online, apri due sessioni indipendenti e premi **Pronto per il multiplayer** in entrambe.

## Officina e allenamento

L'esempio iniziale cerca il nemico, usa il sensore frontale per saltare vicino a un ostacolo e conserva energia per combattere. Quando non avanza prova la direzione opposta. L'editor conserva la bozza della sessione e le versioni salvate del profilo. **Ripristina esempio iniziale** chiede conferma prima di sostituire il contenuto dell'editor.

In allenamento puoi scegliere Facile, Medio o Difficile. Sono tre livelli dello stesso programma Python eseguito nel runner WASI con le stesse statistiche del giocatore. La strategia usa soltanto sensori e memoria del proprio robot. Le vecchie richieste API con i nomi `semplice`, `difensiva` e `aggressiva` vengono associate ai nuovi livelli.

## Debugger e replay

Nell’officina seleziona **Registra debugger Python** prima di avviare l’allenamento o entrare in coda. Durante l’incontro espandi **Debugger** sotto il tuo robot e usa **Registra i prossimi turni** per cambiare il tracciamento. Le righe evidenziate, le variabili e gli errori arrivano dal tuo programma eseguito in CPython WASI. Il pannello dell’altro robot mostra la cronologia delle azioni pubbliche. Il confronto privato fra versioni permette di osservare entrambi i programmi del proprietario.

Apri **Riproduci incontro** o scegli una partita dallo storico. **Turno successivo** mette in pausa e avanza alla prossima decisione. Puoi cambiare velocità, trascinare il cursore o riutilizzare il seed in officina. Il sorgente è quello congelato all’ingresso in coda. Per i replay v0.1 sono disponibili i frame originali e i messaggi privati salvati. Il debugger e l’avanzamento per decisione richiedono una registrazione v0.2.

Ogni seed v0.2 seleziona una fabbrica, un deposito, un laboratorio o una centrale. Gli elementi con bordo metallico chiaro sono solidi. I simboli verdi indicano le stazioni di ricarica. Il triangolo identifica A e il rombo B.

## Sviluppo locale

Servono Linux, Python 3.12, Node.js 24 e accesso a PyPI, npm e GitHub per l’installazione. Il runtime CPython WASI viene scaricato con versione e SHA-256 fissati. La compilazione del modulo WASM all’avvio può richiedere qualche secondo.

```sh
bash scripts/install.sh
.venv/bin/uvicorn server.app:app --host 127.0.0.1 --port 8765
```

In un secondo terminale, dalla stessa directory:

```sh
npm --prefix client run dev
```

Apri `http://localhost:3000`. Vite inoltra `/api/*` e `/ws/*` al server sulla porta 8765. Per puntare a un backend diverso, imposta `SCRAP_BACKEND` prima di avviare Vite. La prova del codice e le partite restituiscono 503 se la sonda WASI di avvio fallisce.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.benchmark
.venv/bin/python -m scripts.measure
.venv/bin/python -m scripts.tournament --seconds 20
npm --prefix client run build
```

Il database di sviluppo viene creato in `data/scraporithm.sqlite3`. Per una prova rapida, imposta `SCRAP_DURATION=8 SCRAP_COUNTDOWN=1` sul processo backend. Il punteggio di fine partita segue il tempo simulato.

Per il test browser usa un’istanza locale dedicata con `SCRAP_DURATION=7`, il countdown predefinito e Chromium installato. Con frontend e backend avviati esegui `node client/tests/battle.mjs` e `node client/tests/training.mjs`. Puoi impostare `CHROMIUM` per il percorso dell’eseguibile e `SCRAP_TEST_URL` per l’indirizzo dell’istanza di test. Il secondo test usa profilo, viewport e input touch di iPhone 13.

## Docker e VPS

```sh
docker compose build
SCRAP_SECURE_COOKIES=0 docker compose up -d
```

Per una prova Docker via HTTP locale usa la porta 8390. In produzione, avvia Compose con `SCRAP_SECURE_COOKIES=1` e pubblica il servizio loopback attraverso l’host HTTPS. [Esempio per Caddy sul VPS](deploy/Caddyfile.vps.example)

Il container Caddy serve il client compilato e inoltra API e WebSocket sulla rete privata di Compose. SQLite usa il volume `scrap-data`. Mantieni una sola replica backend: matchmaking, sessioni di combattimento e connessioni attive risiedono nella memoria di quel processo. L’archivio SQLite conserva i profili, le versioni e gli incontri conclusi. Copia il database con il comando di backup di SQLite o con il servizio fermo.

Il backend ha un limite predefinito di 640 MiB e 1,25 CPU. Il frontend usa al massimo 96 MiB e 0,25 CPU. La durata del match, la frequenza delle decisioni, la porta HTTP e i limiti sono configurabili. Verifica latenza e risorse sulla macchina di destinazione con un carico rappresentativo prima di aprire il servizio al pubblico. [Configurazione di esempio](.env.example)

- [API Python e guida per i giocatori](docs/api-python.md)
- [Architettura, isolamento e bilanciamento](docs/architettura.md)
- [Misure e collaudo v0.2](docs/verifica.md)
