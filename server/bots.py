SIMPLE = """def turno(robot):
    nemico = robot.scan()
    if nemico.visibile:
        robot.muovi("fermo")
        robot.mira(nemico)
        robot.spara()
    else:
        robot.muovi("destra" if robot.x < 480 else "sinistra")
        robot.salta()
"""
DEFENSIVE = """def turno(robot):
    nemico = robot.scan()
    if nemico.visibile:
        distanza = abs(robot.x - nemico.x)
        robot.muovi("fermo")
        robot.mira(nemico)
        if distanza < 150 and robot.energia > 35 and robot.cooldown > 5:
            robot.scudo()
            robot.salta()
        else:
            robot.spara()
    else:
        robot.muovi("destra" if robot.x < 480 else "sinistra")
        robot.salta()
"""
AGGRESSIVE = """def turno(robot):
    nemico = robot.scan()
    destra = nemico.x > robot.x if nemico.visibile else robot.x < 480
    robot.muovi("destra" if destra else "sinistra")
    if nemico.visibile:
        robot.mira(nemico)
        robot.spara()
    if robot.energia > 35:
        robot.salta()
"""
BOTS = {"semplice": SIMPLE, "difensiva": DEFENSIVE, "aggressiva": AGGRESSIVE}
