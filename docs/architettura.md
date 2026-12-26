# Architettura e regole

- `engine` gestisce collisioni, fisica, visibilità, proiettili ed esito. Seed e arene simmetriche sono riproducibili. Il transito può avvenire lungo il pavimento superando i ripari con un salto. A parità di intenzioni l’avanzamento è deterministico.
- `server` gestisce una battaglia attiva e una coda FIFO condivisa tra allenamento e multiplayer. Il programma e le armi vengono fissati all’ingresso in coda. La disconnessione dello spettatore o di un giocatore non interrompe la simulazione. La lobby permette di rientrare.
- `client` usa Vite, CodeMirror e Phaser. Il server manda frame autorevoli via WebSocket. Il client interpola le posizioni e mostra le viste dei sensori dai raggi e bersagli presenti nel frame.
- SQLite registra una traccia condivisa compressa per partita e conserva fino a dieci riferimenti per profilo. I messaggi privati risiedono separatamente. La riproduzione usa frame registrati, insieme a seed, layout, versione del motore, equipaggiamento e stato iniziale. Gli script possono usare valori non deterministici, come l’ora o numeri casuali. Questi non influiscono sulla riproducibilità dei frame salvati.

## Isolamento

Il backend invia richieste limitate a un processo worker separato. Wasmtime istanzia CPython WASI da zero a ogni turno. Il guest vede soltanto la propria richiesta tramite stdin e la libreria standard WASI montata in sola lettura. Non eredita ambiente, rete, directory del progetto, file del server, socket Docker o credenziali. Il worker accetta risposte composte da dati e il motore convalida i singoli comandi. I bot condividono il modulo compilato ma non istanze, file di richiesta o memoria.

Limiti per turno: 12.000 byte di codice, 64 MiB di memoria lineare, 1,8 miliardi di unità di fuel, interruzione a epoche di circa 500 ms e limite dei file di output di 8 KiB. Il processo supervisore applica anche un timeout di 2 secondi alla risposta e riavvia il worker dopo un’interruzione del protocollo. Le unità di fuel includono l’avvio di CPython e non equivalgono a istruzioni Python. La disponibilità richiede una sonda eseguita nello stesso sandbox.

Profili facoltativi con Argon2id e cookie di sessione HttpOnly, SameSite Strict e Secure sotto HTTPS. Le operazioni di modifica e i WebSocket verificano l’origine del browser. La build Docker aggiunge filesystem backend in sola lettura con volume SQLite e directory temporanea dedicati, utente non privilegiato e rete backend interna.

## Bilanciamento

| Arma | Danni | Energia | Ricarica |
| --- | ---: | ---: | ---: |
| Standard | 12 | 9 | 15 tick |
| Rapida | 5 | 5 | 7 tick |
| Pesante | 25 | 23 | 33 tick |

Due robot partono con 100 integrità e 100 energia. Recuperano 0,18 energia per tick, più 0,6 vicino alla stazione. Lo scudo riduce il danno a un terzo, arrotondato per difetto, con minimo 1 e blocca il fuoco del robot protetto. L’eliminazione conclude la partita. Alla scadenza vince chi conserva più integrità, con pareggio a parità.

Gli ospiti usano la standard. I profili possono scambiare tre punti per la rapida e sei per la pesante. Un incontro online tra profili assegna tre punti al vincitore e uno agli altri partecipanti, al massimo una ricompensa per coppia di profili al giorno. Allenamento e incontri con ospiti non assegnano punti. Tutti usano lo stesso telaio, con un massimo di due armi distinte e cooldown condiviso.

## Aggiornamento 0.2

La simulazione usa scadenze assolute relative all’istante di partenza. Il lavoro eseguito dal runner rientra nel tempo già trascorso fra due scadenze. Il server esegue comunque ogni tick ed entrambe le decisioni sullo stesso stato. I frame di decisione contengono il tick iniziale del turno. Il client riutilizza lo sfondo statico e aggiorna la grafica dinamica. Le viste individuali usano esclusivamente i raggi e i bersagli presenti nei sensori originali.

Il generatore varia famiglia, distanze, quote, larghezze, coperture, stazioni e passerella centrale continua o interrotta. Prima di accettare il layout, due simulazioni usano le stesse routine di salto, gravità e collisione del motore. Una attraversa il piano basso, l’altra atterra sui livelli superiori e supera l’eventuale interruzione. La simmetria orizzontale garantisce il percorso inverso e le stesse possibilità di accesso per entrambi i robot.

Il tracciamento avviene solo su richiesta con `sys.settrace` nel guest e filtro `bot.py`. Il worker convalida righe, tipi, dimensioni, valori, intenzioni e limite complessivo della risposta. Gli eventi sono dati diagnostici prodotti nel dominio del bot, che può modificare i propri hook. Il motore calcola l’esito indipendentemente da questi dati.

Il server ricava i robot autorizzati dalla sessione, anche quando il client richiede un cambio di tracciamento. Il WebSocket invia i sorgenti solo al proprietario e filtra ogni frame privato. SQLite conserva un’unica traccia pubblica in `replays.payload`. La colonna `history.private_events` contiene per ciascun proprietario i suoi messaggi, sorgenti e turni tracciati compressi. Il lettore riconosce anche il precedente formato con soli messaggi indicizzati per frame. La memoria dei bot resta nel runner e nel motore. Il recupero dei replay richiede l’identità del partecipante.
