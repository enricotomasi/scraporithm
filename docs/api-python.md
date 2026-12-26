# API Python

Definisci `turno(robot)`. Il motore avanza a 30 tick al secondo. Di default richiama ciascun bot ogni cinque tick, circa 167 ms di simulazione. La posizione usa pixel con origine in alto a sinistra. L’asse y cresce verso il basso.

```python
def turno(robot):
    nemico = robot.scan()
    robot.muovi("destra" if robot.direzione == 1 else "sinistra")
    if robot.a_terra and nemico.distanza_ostacolo is not None and nemico.distanza_ostacolo < 48 and robot.energia >= 24:
        robot.salta()
    if nemico.visibile:
        robot.mira(nemico)
        if robot.cooldown == 0 and robot.energia >= 18:
            robot.spara()
```

| API | Comportamento |
| --- | --- |
| `robot.scan()` | Rilevamento all’inizio del turno. `visibile` segnala se il nemico è nel semipiano davanti al robot, entro 420 px e con linea di vista. Gli attributi `x` e `y` del bersaglio sono presenti quando è visibile. `ostacoli` elenca i punti solidi rilevati. `raggi` elenca le terne `[x, y, colpito]` del sensore. |
| `robot.muovi("sinistra")`, `"destra"`, `"fermo"` | Imposta il movimento persistente tra decisioni. Una direzione non nulla orienta i sensori per il turno successivo. |
| `robot.salta()` | Salta se su una superficie e con almeno 4 energia. |
| `robot.mira(nemico)` o `robot.mira(x, y)` | Mira alle coordinate richieste per il turno corrente. La mira può cambiare l’orientamento. |
| `robot.spara()` | Richiede un colpo con l’arma selezionata. Servono energia, cooldown a zero e scudo spento. Senza mira spara nella direzione del robot. |
| `robot.scudo()` | Consuma 12 energia e attiva lo scudo per 18 tick. |
| `robot.seleziona_arma(slot)` | Seleziona un indice disponibile, da zero. Il cooldown è condiviso. |
| `robot.posizione`, `robot.x`, `robot.y`, `robot.energia`, `robot.integrita`, `robot.scudo_attivo`, `robot.arma`, `robot.cooldown` | Stato osservabile all’inizio del turno. Scudo e cooldown sono misurati in tick rimanenti. |
| `robot.memoria` | Dizionario privato con valori JSON, massimo 1024 byte. È l’unico stato dello script conservato tra decisioni. |
| `robot.a_terra`, `robot.direzione` | Stato proprio a terra e orientamento, rispettivamente booleano e −1/1. |
| `robot.scan().distanza_ostacolo` | Distanza in pixel del primo solido lungo il raggio frontale. Vale `None` se il raggio non trova ostacoli. |
| `robot.scan().ricariche`, `robot.in_ricarica` | Coordinate delle stazioni visibili e presenza del robot nel raggio di ricarica. Le stazioni coperte dai solidi non vengono rivelate. |
| `robot.casuale` | Numero fra 0 e 1 riproducibile con seed dell'arena e tick. Entrambi i bot ricevono lo stesso valore al medesimo tick. |

Per ogni tipo di comando vale l’ultima chiamata del turno. Il motore applica movimento, selezione, salto, scudo, mira e fuoco in quest’ordine. Le decisioni dei due bot leggono lo stesso stato iniziale. Il motore ignora intenzioni non valide o azioni che non possono essere eseguite.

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
