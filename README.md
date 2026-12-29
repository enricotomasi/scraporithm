# Scraporithm · v0.6.0

**Write code. Build bots. Watch them fight.**

[Play online](https://scraporithm.enricotomasi.it/) · [Gioca online](https://scraporithm.enricotomasi.it/) · [English](#english) · [Italiano](#italiano)

## English

**Scraporithm is a programming game where your code fights for you.** Two robots programmed in Python battle in a 2D platform arena. Open the workshop as a guest, edit your robot's program and start a training match. For an online match, open two independent sessions and select **Pronto per il multiplayer** (Ready for multiplayer) in both.

### Live arena and free Tokens

The home page opens the live arena. When a public human match is not running and at least one spectator is connected, two of ten distinct CPU programs are randomly selected for a short exhibition. Human matches take priority, private training is never broadcast, and CPU exhibitions stop when all spectators leave. There is only one runner and one match at a time; exhibition duration defaults to 60 seconds.

Every guest receives 100 free virtual **Tokens**, managed server-side. Predict A or B from public integrity/energy/state and the displayed dynamic multiplier: 1–25 Tokens, one prediction per match, fixed odds at acceptance, no predictions by participants or near the end. Your predicted robot is marked with a private checkmark in the arena, the robot card and the prediction button. The locked multiplier remains separate from the live multiplier. The final Token is protected: the maximum stake is your balance (up to 25), but the debit cannot reduce it below one. A draw, interruption or server restart refunds only the actual debit; a win pays the locked gross amount less any protected part, with at least one Token profit for a protected single-Token win. Purchases also leave one Token. Tokens have no real-world value: they cannot be bought, redeemed, transferred or converted to money or cryptocurrency. Registration only asks for username/password and atomically transfers the guest balance, unlocked components and pending predictions to the new account. Logging into an existing account never adds a guest balance.

The standard component and workshop are free forever. Optional alternative components retain their existing same-physics trade-offs and maximum two equipped; cosmetic patterns are visual only and preserve the A/B markings. Qualified human online play earns 3 Tokens for a win or 1 for another outcome, with a once-per-opponent daily limit and 10 Tokens total per UTC day. A genuinely active free training at a balance of one can restore 5 Tokens once per UTC day, within that cap. These provisional economy values may be adjusted after playtesting.

### Close-range combat

The robots now have a larger, more readable illustration with a visible front arm. A registered player's nickname appears next to Robot A/B; guests are identified as Ospite, while automatic opponents retain their A/B identifiers. The server controls all damage. Ranged weapons take longer to recharge; a Python program can call `robot.colpisci()` to strike at very close range, with less damage than a shot. An actual collision causes low contact damage and cannot be farmed every tick while the robots remain touching. The starter bot retreats when energy is low. Read the [Python API](docs/api-python.md) for action limits and available sensors.

### Workshop and training

The starter program searches for the opponent, uses its front sensor to jump near obstacles and saves energy for combat. When it cannot make progress, it first attempts to cross the obstacle, then tries the opposite direction. It also repositions after brief stops during an encounter. The editor keeps the session draft and the profile's saved versions. **Ripristina esempio iniziale** (Restore starter example) asks for confirmation before replacing the editor contents.

The two robot sensor views are compact overlays in the upper corners of the arena, with a single button to hide or show both.

Training offers Easy, Medium and Hard difficulty. These are three levels of the same Python program, executed in the WASI runner with the same stats as the player's robot. Its strategy only uses its own robot's sensors and memory. Older API requests using the names `semplice`, `difensiva` and `aggressiva` are mapped to the new levels.

### Debugger and replays

In the workshop, select **Registra debugger Python** (Record Python debugger) before starting training or joining the queue. During the match, expand **Debugger** below your robot and use **Registra i prossimi turni** (Record the next turns) to change tracing. Highlighted lines, variables and errors come from your program running in CPython WASI. The other robot's panel shows the history of its public actions. Private comparisons between versions let the owner inspect both of their programs.

Select **Riproduci incontro** (Replay match) or choose a match from the history. **Turno successivo** (Next turn) pauses playback and advances to the next decision. You can change speed, drag the timeline slider or reuse the seed in the workshop. The source code is the snapshot frozen on entering the queue. For v0.1 replays, the original frames and saved private messages are available. Debugger and decision-by-decision playback require a v0.2 recording.

Each v0.2 seed selects a factory, warehouse, laboratory or power station. Elements with a light metal outline are solid. Green symbols identify charging stations. A triangle identifies robot A and a diamond identifies robot B.

### Local development

Linux, Python 3.12, Node.js 24 and access to PyPI, npm and GitHub are required for installation. The CPython WASI runtime is downloaded with a pinned version and SHA-256 hash. Compiling the WASM module at startup may take a few seconds.

```sh
bash scripts/install.sh
.venv/bin/uvicorn server.app:app --host 127.0.0.1 --port 8765
```

In a second terminal, from the same directory:

```sh
npm --prefix client run dev
```

Open `http://localhost:3000`. Vite forwards `/api/*` and `/ws/*` to the server on port 8765. To use a different backend, set `SCRAP_BACKEND` before starting Vite. Code testing and matches return HTTP 503 if the startup WASI health probe fails.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.benchmark
.venv/bin/python -m scripts.measure
.venv/bin/python -m scripts.tournament --seconds 20
npm --prefix client run build
```

The development database is created at `data/scraporithm.sqlite3`. For a quick test, set `SCRAP_DURATION=8 SCRAP_COUNTDOWN=1` on the backend process. The default match limit is 150 seconds after the starting countdown. If the time expires without a knockout, the match is a draw, regardless of remaining integrity. The server also enforces a real-time deadline if simulation falls behind; the arena displays the remaining time and the result reason.

For browser tests, use a dedicated local instance with `SCRAP_DURATION=7`, the default countdown and Chromium installed. With the frontend and backend running, execute `node client/tests/battle.mjs`, `node client/tests/training.mjs`, `node client/tests/live.mjs` and `node client/tests/identity.mjs`. Set `CHROMIUM` to the executable path and `SCRAP_TEST_URL` to the test instance address if needed. The second test uses an iPhone 13 profile, viewport and touch input.

### Docker and VPS

```sh
docker compose build
SCRAP_SECURE_COOKIES=0 docker compose up -d
```

For a local Docker test over HTTP, use port 8390. In production, start Compose with `SCRAP_SECURE_COOKIES=1` and expose the loopback service through the HTTPS host. [Example Caddy configuration for a VPS](deploy/Caddyfile.vps.example)

The Caddy container serves the compiled client and forwards API and WebSocket traffic over the private Compose network. SQLite uses the `scrap-data` volume. Keep a single backend replica: matchmaking, battle sessions and active connections live in that process's memory. The SQLite database retains profiles, program versions and completed matches. Back it up using SQLite's backup command or while the service is stopped.

The backend is limited by default to 640 MiB and 1.25 CPU. The frontend is limited to 96 MiB and 0.25 CPU. Match duration, decision rate, HTTP port and resource limits are configurable. Verify latency and resource usage on your target machine under a representative load before opening the service to the public. [Example configuration](.env.example)

- [Python API and player guide (Italian)](docs/api-python.md)
- [Architecture, isolation and balancing (Italian)](docs/architettura.md)
- [v0.2 measurements and testing (Italian)](docs/verifica.md)

---

## Italiano

**Scraporithm è un gioco di programmazione in cui a combattere è il tuo codice.** Due robot programmati in Python si affrontano in un’arena platform 2D. Apri l’officina come ospite, modifica il programma e avvia un allenamento. Per una partita online, apri due sessioni indipendenti e premi **Pronto per il multiplayer** in entrambe.

### Arena in diretta e Token gratuiti

La home apre l’arena in diretta. Se non c’è una partita umana pubblica e almeno uno spettatore è collegato, vengono sorteggiati due dei dieci algoritmi CPU distinti per una breve esibizione. Le partite umane hanno priorità, gli allenamenti privati non sono trasmessi e le esibizioni si fermano quando non restano spettatori. Esiste un solo runner e una sola partita alla volta; l’esibizione dura al massimo 60 secondi per impostazione predefinita.

Ogni ospite riceve 100 **Token** virtuali gratuiti, gestiti dal server. Pronostica A o B osservando integrità, energia e stato pubblico: da 1 a 25 Token, un pronostico per incontro, quota fissata alla conferma; esclusi i partecipanti e le fasi finali. Il robot scelto è evidenziato privatamente con una spunta nell’arena, nella scheda e sul pulsante del pronostico; la quota fissata resta distinta da quella attuale. L’ultimo Token è protetto: la puntata massima è il saldo (fino a 25), ma l’addebito non può farlo scendere sotto uno. Patta, interruzione e riavvio rimborsano soltanto i Token realmente scalati; una vittoria accredita il lordo alla quota fissata meno la parte protetta, con almeno un Token di guadagno quando si vince puntando il solo Token protetto. Anche gli acquisti lasciano un Token. I Token non hanno valore reale: non si comprano, non si riscattano, non si trasferiscono e non si convertono in denaro o criptovalute. Registrarsi richiede solo nome utente e password e trasferisce atomicamente saldo ospite, componenti e pronostici pendenti al nuovo profilo. Accedere a un profilo esistente non accredita il saldo ospite.

Arma standard e Officina restano sempre gratuite. I componenti alternativi conservano i compromessi della fisica esistente e al massimo due sono equipaggiabili; le livree sono solo estetiche e mantengono le marcature A/B. Una partita online umana qualificata assegna 3 Token al vincitore o 1 agli altri, una volta per avversario al giorno e fino a 10 Token totali per giorno UTC. A saldo di un Token, un allenamento gratuito realmente attivo può restituire 5 Token una volta per giorno UTC, entro lo stesso tetto. I parametri dell’economia sono provvisori e potranno essere riequilibrati dopo le prove.

### Combattimento ravvicinato

I robot sono più grandi e leggibili, con un braccio anteriore visibile. Accanto a Robot A/B è mostrato il nome del profilo registrato, oppure Ospite se il giocatore è anonimo; gli avversari automatici mantengono gli identificativi A/B. Il server determina tutti i danni. Le armi a distanza si ricaricano più lentamente; il programma Python può chiamare `robot.colpisci()` per colpire a distanza ravvicinatissima, con un danno inferiore a quello di uno sparo. Un urto effettivo causa un piccolo danno e non viene contato a ogni tick mentre i robot sono a contatto. L'algoritmo iniziale si ritira quando ha poca energia. Limiti delle azioni e sensori disponibili sono descritti nelle [API Python](docs/api-python.md).

### Officina e allenamento

L'esempio iniziale cerca il nemico, usa il sensore frontale per saltare vicino a un ostacolo e conserva energia per combattere. Quando non avanza prova prima a superare l’ostacolo, poi cambia direzione. Durante il duello si riposiziona dopo brevi soste. L'editor conserva la bozza della sessione e le versioni salvate del profilo. **Ripristina esempio iniziale** chiede conferma prima di sostituire il contenuto dell'editor.

Le viste dei sensori dei robot sono sovrapposte negli angoli superiori dell’arena; un pulsante consente di nasconderle e mostrarle.

In allenamento puoi scegliere Facile, Medio o Difficile. Sono tre livelli dello stesso programma Python eseguito nel runner WASI con le stesse statistiche del giocatore. La strategia usa soltanto sensori e memoria del proprio robot. Le vecchie richieste API con i nomi `semplice`, `difensiva` e `aggressiva` vengono associate ai nuovi livelli.

### Debugger e replay

Nell’officina seleziona **Registra debugger Python** prima di avviare l’allenamento o entrare in coda. Durante l’incontro espandi **Debugger** sotto il tuo robot e usa **Registra i prossimi turni** per cambiare il tracciamento. Le righe evidenziate, le variabili e gli errori arrivano dal tuo programma eseguito in CPython WASI. Il pannello dell’altro robot mostra la cronologia delle azioni pubbliche. Il confronto privato fra versioni permette di osservare entrambi i programmi del proprietario.

Apri **Riproduci incontro** o scegli una partita dallo storico. **Turno successivo** mette in pausa e avanza alla prossima decisione. Puoi cambiare velocità, trascinare il cursore o riutilizzare il seed in officina. Il sorgente è quello congelato all’ingresso in coda. Per i replay v0.1 sono disponibili i frame originali e i messaggi privati salvati. Il debugger e l’avanzamento per decisione richiedono una registrazione v0.2.

Ogni seed v0.2 seleziona una fabbrica, un deposito, un laboratorio o una centrale. Gli elementi con bordo metallico chiaro sono solidi. I simboli verdi indicano le stazioni di ricarica. Il triangolo identifica A e il rombo B.

### Sviluppo locale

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

Il database di sviluppo viene creato in `data/scraporithm.sqlite3`. Per una prova rapida, imposta `SCRAP_DURATION=8 SCRAP_COUNTDOWN=1` sul processo backend. Il limite predefinito è 150 secondi dal termine del countdown. Se il tempo scade senza KO, la partita è patta indipendentemente dall’integrità residua. Il server impone anche un limite in tempo reale se la simulazione rallenta; nell’arena sono visibili il tempo rimasto e il motivo del risultato.

Per il test browser usa un’istanza locale dedicata con `SCRAP_DURATION=7`, il countdown predefinito e Chromium installato. Con frontend e backend avviati esegui `node client/tests/battle.mjs`, `node client/tests/training.mjs`, `node client/tests/live.mjs` e `node client/tests/identity.mjs`. Puoi impostare `CHROMIUM` per il percorso dell’eseguibile e `SCRAP_TEST_URL` per l’indirizzo dell’istanza di test. Il secondo test usa profilo, viewport e input touch di iPhone 13.

### Docker e VPS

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
