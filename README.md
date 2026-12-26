# Scraporithm · MVP 0.1

Due robot programmati in Python si affrontano in un’arena platform 2D. Apri l’officina come ospite, modifica il programma e avvia un allenamento. Per una partita online, apri due sessioni indipendenti e premi **Pronto per il multiplayer** in entrambe.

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
npm --prefix client run build
```

Il database di sviluppo viene creato in `data/scraporithm.sqlite3`. Per una prova rapida, imposta `SCRAP_DURATION=8 SCRAP_COUNTDOWN=1` sul processo backend. Il punteggio di fine partita segue il tempo simulato.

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
