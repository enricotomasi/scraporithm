# Verifica Scraporithm 0.6.0

- Cadenza minima delle armi a distanza: standard 30 tick (1 s), rapida 18 (0,6 s), pesante 54 (1,8 s). Il braccio frontale causa 4 danni e costa 3 energia, con ricarica separata di 15 tick; l’urto reale causa 2 danni per robot, una sola volta finché non si separano. Verificati simmetria, ostacoli, distanza, dislivello, scudi, doppio KO, collisione, salto e assenza di danni continui da contatto.
- Esempio iniziale e avversari adattivi: ritirata con energia <=22 e ripresa a >=45, scelta del braccio quando il nemico è raggiungibile. Sei simulazioni tra programmi degli avversari automatici: KO in 11–45 secondi, combattimento ravvicinato o urti in cinque incontri.
- Le illustrazioni passano da circa 25 a 42 pixel di altezza, senza alterare la geometria del motore. Braccio, impatto e colpi sono visualizzati tramite eventi autorevoli del server. A/B e simboli restano leggibili senza distinguere i colori. Nickname pubblico per l'utente registrato, Ospite per il giocatore anonimo; nessun nome fittizio o identificativo privato sui bot automatici. Metadati preservati nei replay nuovi, compatibilità dei replay precedenti.
- Suite completa finale: **78 test Python superati**, inclusi il runner WASI reale, la privacy, l’economia, la compatibilità e i nuovi casi di combattimento. Build TypeScript/Vite completata. Chromium desktop e iPhone 13 emulato: allenamento, multiplayer, spettatore, debugger, ripristino esempio, pronostici, promozione ospite, nomi pubblici e replay superati. Verificate visivamente schermate desktop/mobile. Safari su iPhone fisico non verificato.

## Verifica precedente · v0.5.1

- Il pronostico personale identifica il robot A o B con testo esplicito, spunta e contorno, nella visuale arena, nella scheda e sul pulsante scelto. La quota fissata è separata dalla quota attuale; le marcature si azzerano al cambio partita e non sono condivise con altri spettatori.
- Il saldo non scende sotto un Token. Il server registra puntata e addebito effettivo separatamente, rimborsa soltanto l’addebito e non paga due volte la parte protetta. Se il solo Token protetto viene puntato e il pronostico è corretto, il guadagno minimo è un Token. Gli acquisti conservano la riserva; la ricompensa dell’allenamento gratuito può scattare al saldo minimo.
- Migrazione dei saldi preesistenti a zero dopo il recupero dei pronostici pendenti; compatibilità con inserimenti legacy. Test su perdite, vittorie, rimborsi, riavvio, concorrenza, promozione ospite, acquisti e ricompense. **55 test Python passati**, build TypeScript/Vite completata.

- Chromium desktop e profilo touch iPhone 13: pronostici A/B indipendenti, badge non sovrapposti agli indicatori, quote fissate/attuali, riserva, cambio partita, promozione, spettatore, allenamento, multiplayer, debugger e replay. Ispezione delle schermate desktop/mobile. Safari fisico non verificato.

## Verifica precedente · v0.5.0

- Diretta: una sola esibizione CPU fra dieci programmi distinti, attivata da WebSocket spettatore. Test di lifecycle e priorità verificano che il runner non esegua decisioni a zero spettatori, che una partita umana preempti la CPU e che l'ultimo spettatore disconnesso spenga l'esibizione. Gli allenamenti privati non sono pubblicati.
- Portafogli ospiti da 100 Token esclusivamente virtuali, conversione atomica a profilo, isolamento fra sessioni, rifiuto della doppia conversione, login senza bonus aggiuntivo, componenti/livree e saldo zero verificati. La migrazione conserva colonne e dati legacy; la tabella sessioni originali rimane a quattro colonne, compatibile con rollback 0.4.
- Quote calcolate da stato pubblico, vincolo spettatore collegato e non partecipante, controllo tempo/quote sul server, debito e accredito SQLite atomici, rimborsi su pareggio/annullamento/riavvio, duplicate settlement idempotente, tetti ricompensa verificati.
- Suite Python: 51 test, tutti passati nel collaudo completo. Build TypeScript/Vite completata. Chromium headless desktop e profilo touch iPhone 13: diretta, guest, previsione, promozione, CPU→umano e saldo rimborsato, allenamento, multiplayer, debugger pubblico/privato, replay e viewport. Safari fisico non verificato.

## Verifica precedente · v0.4.0

- Seed deposito segnalato: `1291577648`. Con l’esempio 0.3 contro Facile, i robot raggiungevano x=444 e x=556, si fermavano per la regola di distanza e concludevano per doppio KO dopo 222 tick (7,4 secondi simulati). Non era una collisione bloccante: l’armadietto in mezzo appartiene allo sfondo. Sono stati aggiunti test di riposizionamento dei due robot nei tre livelli usando il runner WASI reale, oltre alla prova che una cassa solida blocca vista e proiettili ma lo sfondo no.
- Limite predefinito invariato di 150 secondi dopo il countdown: se nessun robot subisce un KO, il risultato è patta anche con integrità diversa. Il timer server include anche un limite in tempo reale; un turno incompleto non viene applicato allo scadere. Il risultato distingue KO, doppio KO, tempo scaduto ed errori del programma. Replay precedenti compatibili.
- Viste sensori sovrapposte negli angoli superiori, con pulsante per nasconderle. Sfondo del deposito attenuato e legenda per distinguere decorazioni e ostacoli solidi.
- Suite Python: 39 test passati, compresi privacy, replay, scadenza con guest lento e 1.000 arene percorribili. Build TypeScript/Vite completata. Suite Playwright con Chromium headless 147 completata: allenamento, multiplayer, spettatore, overlay, timer, replay e debugger attivo/disattivo, viewport desktop e mobile; prova touch iPhone 13 sul seed segnalato completata. Safari/iOS reale non verificato.

## Verifica precedente · v0.3.0

## Allenamento adattivo

Il caso originale è stato riprodotto sul seed 8 del deposito con il programma v0.2 eseguito in CPython WASI. Al tick 245 i robot si trovavano ancora ai lati dei ripari, alle coordinate x=320 e x=640, con 2,2 punti energia ciascuno. Un test di regressione esegue lo stesso scenario con il programma v0.3 e controlla movimento, salti ed energia. L'esempio ora continua la corsa mentre salta e cambia direzione quando non avanza.

Il torneo automatico usa 16 seed distribuiti fra fabbrica, deposito, laboratorio e centrale. Entrambi i robot hanno arma standard, stessi sensori, fisica, energia e runtime WASI. Ogni incontro dura al massimo 20 secondi simulati. A indica l'esempio iniziale e B l'avversario.

| Livello | Vittorie A | Pareggi | Vittorie B |
| --- | ---: | ---: | ---: |
| Facile | 10 | 0 | 6 |
| Medio | 4 | 0 | 12 |
| Difficile | 0 | 0 | 16 |

Il benchmark registra inoltre per ogni robot energia minima, tempo complessivo e intervallo più lungo senza spostamento orizzontale, salti, colpi e permanenza vicino a una stazione. La pausa può essere una scelta tattica quando il nemico è visibile. Esegui `python -m scripts.tournament` per ripetere il torneo. Un programma umano sperimentale che anticipa il movimento del bersaglio ha vinto sul seed 8 contro Difficile, con 88 punti vita rimasti. La difficoltà deriva dalle decisioni dello stesso motore, senza modifiche alle statistiche.

Il nuovo test touch usa il profilo iPhone 13 in Chromium e verifica bozza, conferma del ripristino, allenamento, debugger e replay. La prova WebKit resta da eseguire su un dispositivo Safari reale. Il download ufficiale di WebKit nell'ambiente Cloud ha restituito `403 Domain forbidden`, anche in un tentativo esterno alla sandbox.

La suite completa della versione 0.3 è passata con 31 test. TypeScript e Vite hanno completato la build di produzione. La build Docker e il test browser tramite Caddy hanno completato due allenamenti e due partite multiplayer con spettatore, con debugger attivo e disattivato. A riposo, il processo backend e il worker WASI usavano insieme circa 299 MiB RSS, mentre Caddy usava circa 40 MiB. Il limite Docker del backend resta 640 MiB e 1,25 CPU. Queste letture rappresentano i processi a riposo e non il picco di una partita.

## Verifica precedente · v0.2.0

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
