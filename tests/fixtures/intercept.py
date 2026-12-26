def turno(robot):
    vista = robot.scan()
    m = robot.memoria
    dx = vista.x - robot.x if vista.visibile else 480 - robot.x
    robot.muovi("destra" if dx > 0 else "sinistra")
    if not vista.visibile:
        m.clear()
        if (vista.distanza_ostacolo or 500) < 50 and robot.a_terra:
            robot.salta()
        return
    if 80 < abs(dx) <= 165:
        robot.muovi("fermo")
    if robot.a_terra and robot.energia >= 19:
        robot.salta()
    x, y = m.get("precedente", [vista.x, vista.y])
    m["precedente"] = [vista.x, vista.y]
    t = min(16, ((dx**2 + (vista.y-robot.y)**2)**0.5) / 15)
    mira_y = vista.y
    if y != vista.y:
        vy = (vista.y-y)/5 + 1.56
        mira_y = min(394, vista.y + t * (vy + 0.39*(t+1)))
    robot.mira(vista.x + t * (vista.x-x)/5, mira_y)
    robot.spara()
