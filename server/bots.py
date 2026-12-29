"""Programs sent as source to the same WASI runner as player submissions."""
from pathlib import Path

SIMPLE = """def turno(robot):
    vista = robot.scan()
    memoria = robot.memoria
    verso = memoria.get("verso", robot.direzione)
    bloccato = memoria.get("x") == robot.x
    memoria["x"] = robot.x
    muro = vista.distanza_ostacolo

    # Con poca energia salvo la distanza e cerco di recuperare, senza
    # continuare a consumare la riserva in raffiche o colpi ravvicinati.
    if robot.energia >= 45:
        memoria.pop("fuga", None)
    if vista.visibile and robot.energia <= 22:
        memoria["fuga"] = -1 if vista.x > robot.x else 1
    if "fuga" in memoria:
        verso = memoria["fuga"]
        pericolo = vista.visibile and abs(vista.x - robot.x) < 70
        if robot.in_ricarica and not pericolo:
            robot.muovi("fermo")
            return
        salti = memoria.get("fuga_salti", 0) if bloccato else 0
        if robot.a_terra and bloccato and robot.energia >= 8 and salti < 2:
            robot.salta()
            salti += 1
        memoria["fuga_salti"] = salti
        if bloccato and robot.a_terra and salti >= 2 and not pericolo:
            robot.muovi("fermo")
            return
        robot.muovi("destra" if verso == 1 else "sinistra")
        memoria["verso"] = verso
        return

    if vista.visibile:
        verso = 1 if vista.x > robot.x else -1
        distanza = abs(vista.x - robot.x)
        if vista.a_portata:
            robot.muovi("fermo")
            robot.mira(vista)
            if robot.melee_cooldown == 0:
                robot.colpisci()
            elif robot.energia >= 18 and robot.cooldown == 0:
                robot.spara()
            else:
                robot.muovi("sinistra" if verso == 1 else "destra")
            return
        # Quando sono carico posso tentare un colpo di braccio anziché sparare.
        if distanza <= 60 and abs(vista.y - robot.y) <= 12 and robot.energia > 50:
            robot.muovi("destra" if verso == 1 else "sinistra")
            memoria["verso"] = verso
            return
        # Brevi soste, non un duello immobile: poi mi riposiziono.
        if 80 <= distanza < 120 and memoria.get("sosta", 0) < 3:
            robot.muovi("fermo")
            memoria["x"] = None
            memoria["sosta"] = memoria.get("sosta", 0) + 1
        else:
            if distanza < 120:
                verso = -verso
            robot.muovi("destra" if verso == 1 else "sinistra")
            memoria["sosta"] = 0
        memoria["verso"] = verso
        robot.mira(vista)
        if robot.cooldown == 0 and robot.energia >= 18:
            robot.spara()
        return

    memoria["sosta"] = 0
    # Supero l'ostacolo prima di invertire; se il salto non basta,
    # oppure ho poca energia, provo la direzione opposta.
    vicino = muro is not None and muro <= 48 and verso == robot.direzione
    tentativi = memoria.get("tentativi", 0)
    if not bloccato:
        tentativi = 0
    if robot.a_terra and bloccato and (not vicino or robot.energia < 24 or tentativi >= 2):
        verso = -verso
        vicino = False
        tentativi = 0
    if robot.a_terra and vicino and robot.energia >= 24:
        robot.salta()
        tentativi += 1
    memoria["tentativi"] = tentativi
    memoria["verso"] = verso
    robot.muovi("destra" if verso == 1 else "sinistra")
"""


STRATEGY = Path(__file__).with_name("adaptive.py").read_text()
BOTS = {name: f"LIVELLO = {level}\n" + STRATEGY
        for level, name in enumerate(("facile", "medio", "difficile"), 1)}
LEGACY_LEVELS = {"semplice": "facile", "difensiva": "medio", "aggressiva": "difficile"}
