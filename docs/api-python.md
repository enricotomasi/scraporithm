# API Python

Definisci `turno(robot)`. Il motore avanza a 30 tick al secondo. Di default richiama ciascun bot ogni cinque tick, circa 167 ms di simulazione. La posizione usa pixel con origine in alto a sinistra. L’asse y cresce verso il basso.

```python
def turno(robot):
    nemico = robot.scan()
    if nemico.visibile and robot.energia <= 22:
        robot.muovi("sinistra" if nemico.x > robot.x else "destra")
        return
    robot.muovi("destra" if robot.direzione == 1 else "sinistra")
    if robot.a_terra and nemico.distanza_ostacolo is not None and nemico.distanza_ostacolo < 48 and robot.energia >= 24:
        robot.salta()
    if nemico.visibile:
        robot.mira(nemico)
        if nemico.a_portata and robot.melee_cooldown == 0:
            robot.colpisci()
        elif robot.cooldown == 0 and robot.energia >= 18:
            robot.spara()
```

| API | Comportamento |
| --- | --- |
| `robot.scan()` | Rilevamento all’inizio del turno. `visibile` segnala se il nemico è nel semipiano davanti al robot, entro 420 px e con linea di vista. Gli attributi `x` e `y` del bersaglio sono presenti quando è visibile. `a_portata` è vero soltanto per un bersaglio davanti, molto vicino e non coperto da ostacoli, raggiungibile con il braccio. `ostacoli` elenca i punti solidi rilevati. `raggi` elenca le terne `[x, y, colpito]` del sensore. |
| `robot.muovi("sinistra")`, `"destra"`, `"fermo"` | Imposta il movimento persistente tra decisioni. Una direzione non nulla orienta i sensori per il turno successivo. |
| `robot.salta()` | Salta se su una superficie e con almeno 4 energia. |
| `robot.mira(nemico)` o `robot.mira(x, y)` | Mira alle coordinate richieste per il turno corrente. La mira può cambiare l’orientamento. |
| `robot.spara()` | Richiede un colpo con l’arma selezionata. Servono energia, cooldown a zero e scudo spento. Senza mira spara nella direzione del robot. |
| `robot.colpisci()` | Richiede un colpo ravvicinato con il braccio, senza equipaggiamento aggiuntivo: servono almeno 3 energia, cooldown del braccio a zero, scudo spento e bersaglio entro 32 px dal centro, dislivello massimo 12 px, davanti e senza ostacoli. Infligge 4 danni (1 contro scudo). L’attacco valido imposta 15 tick di cooldown separato. |
| `robot.scudo()` | Consuma 12 energia e attiva lo scudo per 18 tick. |
| `robot.seleziona_arma(slot)` | Seleziona un indice disponibile, da zero. Il cooldown è condiviso. |
| `robot.posizione`, `robot.x`, `robot.y`, `robot.energia`, `robot.integrita`, `robot.scudo_attivo`, `robot.arma`, `robot.cooldown`, `robot.melee_cooldown` | Stato osservabile all’inizio del turno. Scudo e i due cooldown sono misurati in tick rimanenti. |
| `robot.memoria` | Dizionario privato con valori JSON, massimo 1024 byte. È l’unico stato dello script conservato tra decisioni. |
| `robot.a_terra`, `robot.direzione` | Stato proprio a terra e orientamento, rispettivamente booleano e −1/1. |
| `robot.scan().distanza_ostacolo` | Distanza in pixel del primo solido lungo il raggio frontale. Vale `None` se il raggio non trova ostacoli. |
| `robot.scan().ricariche`, `robot.in_ricarica` | Coordinate delle stazioni visibili e presenza del robot nel raggio di ricarica. Le stazioni coperte dai solidi non vengono rivelate. |
| `robot.casuale` | Numero fra 0 e 1 riproducibile con seed dell'arena e tick. Entrambi i bot ricevono lo stesso valore al medesimo tick. |

Per ogni tipo di comando vale l’ultima chiamata del turno. Il motore applica movimento, selezione, salto, scudo e mira; in un turno si richiede un solo tipo di attacco. Se si chiamano sia `spara()` sia `colpisci()`, il braccio ha precedenza anche se l’attacco non è valido. I colpi di braccio sono risolti contemporaneamente dopo entrambe le decisioni. Le decisioni dei due bot leggono lo stesso stato iniziale. Il motore ignora intenzioni non valide o azioni che non possono essere eseguite.

## Ritmo di combattimento

| Arma | Danno | Energia | Ricarica |
| --- | ---: | ---: | ---: |
| Standard | 12 | 9 | 30 tick (1 s) |
| Rapida | 5 | 5 | 18 tick (0,6 s) |
| Pesante | 25 | 23 | 54 tick (1,8 s) |
| Braccio ravvicinato | 4 | 3 | 15 tick (0,5 s), separata |

Questi intervalli sono minimi in tempo di simulazione; il codice deve richiedere l’attacco in un turno utile. Quando si urtano mentre si avvicinano, entrambi i robot subiscono 2 danni (1 con scudo). Non possono attraversarsi durante l’impatto, ma possono saltarsi. Restare a contatto non infligge danni continui: bisogna separarsi prima di un nuovo urto. Nel pannello delle azioni `colpo` e `urto` identificano rispettivamente colpo di braccio riuscito e impatto. La ritirata con poca energia è parte delle strategie base e adattive.

```python
def turno(robot):
    robot.memoria["turni"] = robot.memoria.get("turni", 0) + 1
    if robot.memoria["turni"] % 10 == 0:
        robot.salta()
        print("Salto periodico")
```

Il pulsante **Prova codice** esegue un turno WASI sull’arena di prova e mostra intenzioni, messaggi o errori. Un errore esclude le intenzioni del turno e ferma il movimento. Otto errori consecutivi chiudono la partita con sconfitta del bot, o pareggio se i due raggiungono il limite insieme. L’output della console è privato e limitato a 512 caratteri per turno. Gli spettatori vedono le azioni effettive nella telemetria dell’arena.

## Leggere il debugger

Il tick indicato è quello di inizio della decisione. Il sorgente mostra l’ultima riga rilevata da CPython, anche nelle funzioni ausiliarie. Le ultime otto righe tracciate includono numero e nome della funzione. Il pannello mostra al massimo due funzioni e sei variabili per funzione, raccolte all’uscita o durante un’eccezione. Sono ammessi valori semplici come numeri finiti, booleani, stringhe di massimo 48 caratteri e `None`. I nomi che iniziano con `_` e gli oggetti complessi sono esclusi. Le intenzioni sono le richieste del programma, mentre il pannello delle azioni mostra ciò che il motore ha applicato.

Ogni turno ha un budget di 256 eventi CPython per il debugger. Quando viene raggiunto, la traccia si ferma e il programma continua entro i limiti WASI. In caso di timeout o interruzione forzata il pannello può mostrare soltanto l’errore. I turni eseguiti a debugger spento non hanno dettagli ricostruibili. Cambiare l’interruttore durante il combattimento ha effetto dalle prossime decisioni.
