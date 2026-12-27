"""Programs sent as source to the same WASI runner as player submissions."""
from pathlib import Path

SIMPLE = """def turno(robot):
    vista = robot.scan()
    memoria = robot.memoria
    verso = memoria.get("verso", robot.direzione)
    bloccato = memoria.get("x") == robot.x
    memoria["x"] = robot.x
    muro = vista.distanza_ostacolo

    if vista.visibile:
        verso = 1 if vista.x > robot.x else -1
        distanza = abs(vista.x - robot.x)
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
