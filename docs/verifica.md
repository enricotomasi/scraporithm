# Verifica Scraporithm 0.2.0

## Tempi

La prova usa 201 tick a 30 Hz, seed 42, due bot semplici e una decisione ogni cinque tick. Il cronometro parte a worker inizializzato e comprende cinque secondi di countdown. Le misure sono singole esecuzioni sulla stessa macchina Cloud. Il generatore produce layout diversi fra versioni.

| Versione | Gioco simulato | Gioco reale | Totale | CPU worker | RSS worker al termine |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.1 · 521ce34 | 6,70 s | 11,39 s | 16,39 s | 4,95 s | 274 MiB |
| 0.2 · tracciamento spento | 6,70 s | 6,86 s | 11,86 s | 4,92 s | 275 MiB |
| 0.2 · entrambi tracciati | 6,70 s | 6,87 s | 11,87 s | 5,09 s | 275 MiB |

La v0.2 riduce di circa il 40% il tempo attivo in questo scenario. Usa scadenze cumulative e conserva tutti i tick. Il costo CPU di due decisioni lente può ancora superare il budget del turno. Ripeti la misura dalla radice con `.venv/bin/python -m scripts.measure`. Per confrontare la v0.1 usa lo stesso script su quel commit.

Nei campioni Docker sotto carico, server e worker insieme occupavano circa 331–338 MiB RSS e il 69–80% di un core. Caddy occupava 55–56 MiB RSS e lo 0–2% di un core. I campioni sono letture di `/proc` a intervalli di un secondo, con possibili pagine condivise conteggiate due volte. I limiti Compose e WASI restano quelli della v0.1. Il comportamento sul VPS condiviso e il consumo durante partite lunghe con molti spettatori richiedono misure sul sistema di destinazione.

## Controlli superati

- **22 test pytest** inclusi 1.000 seed, percorsi alto e basso con fisica reale, simmetria, collisioni, visibilità, danni, cooldown, fine incontro e riproducibilità.
- Tracciamento di funzioni ausiliarie e variabili semplici, esclusione degli oggetti complessi, limite eventi, errori Python, loop infinito, memoria eccessiva, accessi vietati, validazione di dati del guest.
- Due client indipendenti e uno spettatore via WebSocket con debugger acceso e spento. Controllo dei payload per ciascuna identità, cambio debugger non autorizzato, confronto del sorgente congelato dopo un nuovo salvataggio, replay privati, traccia condivisa e rotazione dello storico.
- **Chromium e Docker Compose** con client di produzione, API e WebSocket tramite Caddy. Eseguiti due allenamenti e due partite online da sette secondi simulati con countdown da cinque secondi, attivazione e disattivazione in diretta, replay con pausa, avanzamento per turno e ripresa a 2×, spettatore e giocatore su viewport da 375 px. BuildKit ha usato il certificato del proxy Cloud come secret temporaneo.
- **Compatibilità SQLite** verificata anche generando una partita reale con il codice del commit `521ce34` e riproducendola fino alla fine nel browser mobile con il server v0.2.
- TypeScript e Vite hanno completato la build. Vite segnala un bundle principale da circa 500 kB gzip.

## Limiti

I replay v0.1 usano layout e frame salvati. Riutilizzando un vecchio seed in un nuovo allenamento si applica il generatore v0.2. Per i turni con tracing disattivato, i dettagli privati di esecuzione non sono disponibili. Un arresto forzato del guest può impedire il recupero degli ultimi eventi. La coda e gli incontri in corso continuano a risiedere in memoria.

## Verifica precedente · MVP 0.1

- `python -m pytest -q`: 16 test passati. Copertura di motore, esecuzione WASI di Python, errori, fuel e timeout, isolamento di file e rete, allenamento, matchmaking, spettatore, replay, profili e limite storico.
- `npm --prefix client run build`: controllo TypeScript e build di produzione riusciti. Vite segnala un bundle principale di circa 497 kB gzip.
- Chromium headless ha completato la modifica del codice nell’editor, la verifica delle intenzioni, una partita completa di allenamento, seek e riuso del seed da replay, un incontro tra due sessioni indipendenti e la disconnessione dello spettatore su viewport da 375 px senza overflow orizzontale. Il percorso è passato sia con Vite sia con la build servita da Caddy in Docker.
- Le immagini Docker sono state costruite nel Cloud usando il certificato del proxy come secret BuildKit. UI, API e WebSocket sono stati verificati via Caddy. I limiti sono dichiarati in Compose. Il daemon Cloud non ha fornito statistiche cgroup per container affidabili.
- Misurazione indicativa su una finestra di 10 s di una partita Docker: server e worker insieme 313–316 MiB RSS e 38–49% di un core. Caddy circa 54 MiB RSS e 0–1% di un core. La somma RSS può includere pagine condivise. Il benchmark di 40 decisioni ha misurato 82 ms di mediana e 122 ms al 95° percentile sul Cloud. Il tempo reale di un match può superare quello simulato quando le decisioni saturano il processore.
- Il VPS destinatario e il suo reverse proxy HTTPS restano da verificare. Match attivi e coda sono in memoria. I replay ospite sono temporanei, con cache delle ultime quattro partite concluse e scadenza dopo dieci minuti.

## Controllo dipendenze prima del rilascio (26 dicembre 2026)

- Aggiornati Vite a 7.3.8, esbuild a 0.28.2 e pytest a 9.0.3. `npm audit` completo: nessuna vulnerabilità segnalata; build TypeScript e Vite riuscita. Il server Vite di sviluppo non viene esposto in produzione.
- `pip-audit` sul lock Python: nessuna vulnerabilità applicabile dopo l’aggiornamento; l’unica segnalazione esclusa dal controllo è [CVE-2026-34983](https://github.com/advisories/GHSA-hfr4-7c6c-48w2), che secondo il fornitore riguarda esclusivamente Wasmtime 43.0.0 con clonazione del linker host. Il progetto usa 42.0.0 e non clona il linker; nessuna modifica al sandbox.
