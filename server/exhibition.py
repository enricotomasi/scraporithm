"""Ten named CPU exhibition programs, executed with the public robot API."""
from server.bots import SIMPLE, BOTS

COMMON = '''
def passo(robot, verso):
    robot.muovi("destra" if verso>0 else "sinistra" if verso<0 else "fermo")

def esplora(robot, m, vista, soglia=48):
    verso=m.get("verso",robot.direzione)
    if robot.a_terra and m.get("x")==robot.x:
        verso=-verso
    if robot.x<36 or robot.x>924:
        verso=1 if robot.x<36 else -1
    m["x"]=robot.x
    m["verso"]=verso
    passo(robot,verso)
    if robot.a_terra and robot.energia>24 and vista.distanza_ostacolo is not None and vista.distanza_ostacolo<=soglia:
        robot.salta()

def fuoco(robot, vista):
    if vista.visibile:
        robot.mira(vista)
        if vista.a_portata and robot.melee_cooldown==0 and robot.energia>=3:
            robot.colpisci()
        elif robot.cooldown==0 and robot.energia>=18:
            robot.spara()
'''
def program(body):
    return COMMON + "\ndef turno(robot):\n    m=robot.memoria\n    vista=robot.scan()\n" + body

CPU_PROGRAMS = {
    "Esploratore": SIMPLE,
    "Prudente": BOTS["facile"],
    "Equilibrato": BOTS["medio"],
    "Reattivo": BOTS["difficile"],
    "Acrobata": program('''    esplora(robot,m,vista)
    if robot.a_terra and robot.energia>55 and robot.casuale<.3:
        robot.salta()
    fuoco(robot,vista)
'''),
    "Pendolare": program('''    # Percorre l'arena avanti e indietro indipendentemente dal bersaglio.
    if robot.x<100: m["verso"]=1
    if robot.x>860: m["verso"]=-1
    esplora(robot,m,vista)
    fuoco(robot,vista)
'''),
    "Guardiano": program('''    esplora(robot,m,vista)
    if vista.visibile and robot.energia>48 and not robot.scudo_attivo and robot.casuale<.2:
        robot.scudo()
    fuoco(robot,vista)
'''),
    "Ricaricatore": program('''    if vista.ricariche:
        m["base"]=min(vista.ricariche,key=lambda p:abs(p[0]-robot.x)+abs(p[1]-robot.y))
    if robot.energia<30 and "base" in m:
        verso=1 if m["base"][0]>robot.x else -1
        passo(robot,0 if robot.in_ricarica else verso)
        if robot.a_terra and not robot.in_ricarica and vista.distanza_ostacolo is not None and vista.distanza_ostacolo<40 and robot.energia>15:
            robot.salta()
    else:
        esplora(robot,m,vista)
    fuoco(robot,vista)
'''),
    "Intermittente": program('''    m["turno"]=m.get("turno",0)+1
    if m["turno"]%8<3 and vista.visibile:
        passo(robot,0)
    else:
        esplora(robot,m,vista)
    fuoco(robot,vista)
'''),
    "Errante": program('''    if robot.casuale<.08:
        m["verso"]=-m.get("verso",robot.direzione)
    esplora(robot,m,vista)
    fuoco(robot,vista)
'''),
}
