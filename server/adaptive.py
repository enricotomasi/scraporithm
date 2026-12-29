"""Strategia di allenamento. LIVELLO viene impostato nel sorgente inviato a WASI."""


def cammina(robot, verso):
    robot.muovi("destra" if verso > 0 else "sinistra" if verso < 0 else "fermo")


def turno(robot):
    vista = robot.scan()
    m = robot.memoria
    caso = robot.casuale
    stile = m.setdefault("stile", caso)
    avanti = m.get("avanti", robot.direzione)
    fermo = m.get("x") == robot.x and m.get("cammina")
    m["x"] = robot.x
    m["cammina"] = False
    muro = vista.distanza_ostacolo
    vicino = muro is not None and muro <= 48
    pronto = robot.cooldown == 0 and robot.energia >= 9
    ferito = robot.integrita < m.get("vita", 100)
    m["vita"] = robot.integrita

    # Tutti i livelli possono ritirarsi quando l'energia è troppo bassa.
    # Il ricordo della direzione impedisce la ripartenza appena perdo di
    # vista il nemico; il livello difficile conserva anche la ricerca basi.
    if robot.energia >= 45:
        m.pop("fuga", None)
    if vista.visibile and robot.energia <= 22:
        m["fuga"] = -1 if vista.x > robot.x else 1
    if "fuga" in m:
        pericolo = vista.visibile and abs(vista.x - robot.x) < 70
        if robot.in_ricarica and not pericolo:
            cammina(robot, 0)
            return
        salti = m.get("fuga_salti", 0) if fermo else 0
        if robot.a_terra and fermo and robot.energia >= 8 and salti < 2:
            robot.salta()
            salti += 1
        m["fuga_salti"] = salti
        cammina(robot, m["fuga"])
        m["cammina"] = True
        return

    if LIVELLO == 3:
        if not vista.visibile:
            m.pop("ultimo", None)
        if vista.ricariche:
            m["base"] = min(vista.ricariche, key=lambda p: abs(p[0] - robot.x) + abs(p[1] - robot.y))
        if vista.visibile:
            m["nemico"] = vista.x
            m["ricordo"] = 12
        else:
            m["ricordo"] = max(0, m.get("ricordo", 0) - 1)
        if robot.energia < 16 or (ferito and robot.energia < 30):
            m["ritirata"] = 24
        if robot.energia > 57:
            m["ritirata"] = 0
        if m.get("ritirata", 0) > 0 and "base" in m:
            m["ritirata"] -= 1
            base = m["base"]
            verso = 1 if base[0] > robot.x else -1
            if robot.in_ricarica or (vicino and not vista.visibile and m["ricordo"] and not fermo):
                cammina(robot, 0)
                if robot.in_ricarica and vista.visibile and pronto:
                    robot.mira(vista)
                    robot.spara()
                return
            cammina(robot, verso)
            m["cammina"] = True
            if robot.a_terra and (fermo or vicino or abs(base[0] - robot.x) < 24 and base[1] < robot.y):
                robot.salta()
            return

    if vista.visibile:
        m["tentativi"] = 0
        dx = vista.x - robot.x
        verso = 1 if dx > 0 else -1
        m["avanti"] = verso
        distanza = abs(dx)
        if vista.a_portata:
            robot.mira(vista)
            if robot.melee_cooldown == 0:
                robot.colpisci()
                cammina(robot, 0)
                return
            cammina(robot, -verso)
            m["cammina"] = True
            if pronto:
                robot.spara()
            return
        if LIVELLO == 1:
            if caso < 0.17:
                cammina(robot, 0)
                return
            passo = verso if distanza > 150 else 0
            if passo == 0 and m.get("sosta", 0) >= 3:
                passo = -verso
            m["sosta"] = 0 if passo else m.get("sosta", 0) + 1
            cammina(robot, passo)
            m["cammina"] = passo != 0
            robot.mira(vista)
            if pronto:
                robot.spara()
            return

        # Scansa le raffiche e cerca una distanza da cui sia facile colpire.
        margine = 55 + int(stile * 45)
        if LIVELLO == 2 and stile > .6 and robot.energia >= 55:
            margine = 30
        passo = verso if distanza > margine else 0
        if LIVELLO == 3:
            # Mantieni spazio per schivare ma resta sul lato utile del riparo.
            passo = verso if distanza > 135 + stile * 30 else 0
            if distanza < 68:
                passo = -verso
            if robot.a_terra and robot.energia > 24 and (ferito or distanza > 85):
                robot.salta()
            # Stima il moto solo da osservazioni consecutive.
            if "ultimo" in m:
                x, y = m["ultimo"]
                anticipo = min(1.5, distanza / 75)
                robot.mira(vista.x + (vista.x - x) * anticipo,
                           vista.y + (vista.y - y) * anticipo)
            else:
                robot.mira(vista)
            m["ultimo"] = [vista.x, vista.y]
        else:
            if robot.a_terra and robot.energia > 32 and (ferito or vicino):
                robot.salta()
            robot.mira(vista)
        # Dopo una breve sosta cambio posizione, senza movimento forzato
        # quando la strategia sceglie attivamente di ricaricarsi.
        if passo == 0 and m.get("sosta", 0) >= 3:
            passo = -verso
        m["sosta"] = 0 if passo else m.get("sosta", 0) + 1
        cammina(robot, passo)
        m["cammina"] = passo != 0
        if pronto:
            robot.spara()
        return

    m.pop("ultimo", None)
    if LIVELLO == 3 and m["ricordo"]:
        avanti = 1 if m["nemico"] > robot.x else -1
    m["sosta"] = 0
    tentativi = m.get("tentativi", 0) if fermo else 0
    # Prima tento un salto nella direzione del muro rilevato; cambio
    # strada solo se non posso superarlo oppure i salti non bastano.
    vicino = vicino and robot.direzione == avanti
    if fermo and robot.a_terra and (not vicino or robot.energia <= 20 or tentativi >= 2):
        avanti = -avanti
        vicino = False
        tentativi = 0
    if robot.x < 32 or robot.x > 928:
        avanti = 1 if robot.x < 32 else -1
        vicino = vicino and robot.direzione == avanti
    m["avanti"] = avanti
    m["tentativi"] = tentativi
    if LIVELLO == 1 and caso < 0.12:
        cammina(robot, 0)
        return
    cammina(robot, avanti)
    m["cammina"] = True
    if robot.a_terra and robot.energia > 20:
        if vicino or (LIVELLO >= 2 and stile > 0.5 and caso < 0.09):
            robot.salta()
            if vicino:
                m["tentativi"] += 1
