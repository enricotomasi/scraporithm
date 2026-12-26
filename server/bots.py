"""Programs sent as source to the same WASI runner as player submissions."""
from pathlib import Path

SIMPLE = """def turno(robot):
    vista = robot.scan()
    memoria = robot.memoria
    verso = memoria.get("verso", robot.direzione)

    # Se mi incastro, cambio strada.
    if robot.a_terra and memoria.get("x") == robot.x:
        verso = -verso
    memoria["x"] = robot.x
    memoria["verso"] = verso
    robot.muovi("destra" if verso == 1 else "sinistra")

    # Salto solo se il sensore rileva un ostacolo vicino.
    muro = vista.distanza_ostacolo
    if robot.a_terra and muro is not None and muro <= 48 and robot.energia >= 24:
        robot.salta()

    if vista.visibile:
        if 16 < abs(vista.x - robot.x) < 120:
            robot.muovi("fermo")
            memoria["x"] = None  # Sosta volontaria
        robot.mira(vista)
        if robot.cooldown == 0 and robot.energia >= 18:
            robot.spara()
"""

STRATEGY = Path(__file__).with_name("adaptive.py").read_text()
BOTS = {name: f"LIVELLO = {level}\n" + STRATEGY
        for level, name in enumerate(("facile", "medio", "difficile"), 1)}
LEGACY_LEVELS = {"semplice": "facile", "difensiva": "medio", "aggressiva": "difficile"}
