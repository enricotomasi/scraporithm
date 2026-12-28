import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from engine.game import Game
from runner.process import Runner
from server.app import app, token_hash
from server.economy import prediction
from server.exhibition import CPU_PROGRAMS
from server.matches import Coordinator, Match, Player
from server.storage import database,initialize

CREDENTIALS={"name":"saved_guest","password":"password-test-123"}
PROGRAM="def turno(robot): robot.muovi('fermo')"
STANDARD=("standard",)


@pytest.fixture
def env(tmp_path,monkeypatch):
    monkeypatch.setenv("SCRAP_DB",str(tmp_path/"live.sqlite3"))
    monkeypatch.setenv("SCRAP_COUNTDOWN","0")
    monkeypatch.setenv("SCRAP_DURATION","1")
    monkeypatch.setenv("SCRAP_EXHIBITION_DURATION","20")
    monkeypatch.setenv("SCRAP_SECURE_COOKIES","0")
    initialize()


class FakeRunner:
    def __init__(self):self.calls=0
    def decide(self,code,state,memory,debug=False):
        self.calls+=1
        return {"actions":{"move":"fermo"},"memory":{}}


def test_no_idle_cpu_single_exhibition_and_preemption(env):
    async def run():
        fake=FakeRunner();c=Coordinator(fake)
        worker=asyncio.create_task(c.worker())
        async def until(predicate):
            async with asyncio.timeout(3):
                while not predicate():await asyncio.sleep(.02)
        try:
            await asyncio.sleep(.1)
            assert fake.calls==0 and c.active is None
            assert c.subscribe() and c.subscribe()
            await until(lambda:c.active and c.active.mode=="esibizione" and fake.calls>0)
            first=c.active
            assert len(c.matches)==1 and first.labels[0]!=first.labels[1]
            assert not first.sources("outsider")
            key=c.create((Player("one",None,PROGRAM,STANDARD),Player("two",None,PROGRAM,STANDARD)),"allenamento")
            await until(lambda:c.active and c.active.id==key)
            assert first.canceled.is_set() and first.id not in c.matches
            assert c.public_match() is None
            c.unsubscribe();c.unsubscribe()
            await until(lambda:c.active is None)
            calls=fake.calls;await asyncio.sleep(.15)
            assert fake.calls==calls and not any(m.mode=="esibizione" for m in c.matches.values())
            assert c.viewers==0
        finally:
            worker.cancel();await asyncio.gather(worker,return_exceptions=True)
    asyncio.run(run())


def test_ten_cpu_scripts_real_wasi():
    assert len(CPU_PROGRAMS)==10 and len(set(CPU_PROGRAMS.values()))==10
    runner=Runner()
    try:
        g=Game(8,[STANDARD,STANDARD])
        programs=list(CPU_PROGRAMS.items())
        for i in range(0,len(programs),2):
            pair=programs[i:i+2]
            game=Game(i+8,[STANDARD,STANDARD],3)
            while game.winner is None:
                if game.tick%5==0:
                    states=[game.observe(j) for j in range(2)]
                    for j,(name,code) in enumerate(pair):
                        bot=game.bots[j]
                        result=runner.decide(code,states[j],bot.memory)
                        assert "error" not in result,(name,result)
                        bot.memory=result["memory"]
                        game.apply(j,result["actions"])
                game.step()
            assert game.tick<=90
    finally:runner.close()


def active_public(c,actors=("", "")):
    m=Match("public",(Player("human_a" if actors[0] else "",None,PROGRAM,STANDARD,actor=actors[0]),
                      Player("human_b" if actors[1] else "",None,PROGRAM,STANDARD,actor=actors[1])),8,"online")
    m.phase="in corso";m.accepting=True;m.deadline=time.monotonic()+60
    g=Game(8,[STANDARD,STANDARD],60);m.arena=g.map;m.publish(g.frame())
    c.active=m;c.matches[m.id]=m
    return m


def test_guest_prediction_promotion_inventory_and_no_duplicate_bonus(env):
    # No lifespan needed: a deterministic public frame tests the exact API
    # without waiting a minute for the exhibition's simulation.
    c=Coordinator(FakeRunner());app.state.coordinator=c
    a=TestClient(app);b=TestClient(app)
    assert a.get("/api/session").json()["tokens"]==100
    assert b.get("/api/session").json()["tokens"]==100
    assert a.post("/api/cosmetics/strisce").json()["tokens"]==90
    assert a.post("/api/unlock/rapida").json()["tokens"]==70
    m=active_public(c)
    with database() as db:
        lineage=db.execute("SELECT lineage FROM session_lineages WHERE token=?",(token_hash(a.cookies.get("scrap_session")),)).fetchone()[0]
    q=m.latest["quote"];payload={"pick":"A","stake":25,"odds":q["odds"]["A"],"tick":q["tick"]}
    assert a.post("/api/predictions/public",json=payload).status_code==409  # not actually watching
    c.viewing[lineage]=1
    assert a.post("/api/predictions/public",json={**payload,"odds":130}).status_code==409
    assert a.post("/api/predictions/public",json={**payload,"stake":-1}).status_code==422
    receipt=a.post("/api/predictions/public",json=payload).raise_for_status().json()
    assert receipt["tokens"]==45 and receipt["prediction"]["status"]=="pending"
    assert a.post("/api/predictions/public",json=payload).status_code==409
    assert b.get("/api/predictions/public").json()=={"prediction":None,"tokens":100}
    old=a.cookies.get("scrap_session")
    result=a.post("/api/register",json=CREDENTIALS).raise_for_status().json()
    assert result["tokens"]==45 and "rapida" in result["weapons"] and "strisce" in result["cosmetics"]
    assert a.get("/api/predictions/public").json()["prediction"]["status"]=="pending"
    stale=TestClient(app);stale.cookies.set("scrap_session",old)
    assert stale.post("/api/register",json={**CREDENTIALS,"name":"duplicate"}).status_code==401
    assert a.post("/api/register",json={**CREDENTIALS,"name":"duplicate"}).status_code==409
    from server.economy import settle
    settle("public","pareggio")
    assert a.get("/api/predictions/public").json()["tokens"]==70
    a.post("/api/logout").raise_for_status()
    assert a.get("/api/session").json()["tokens"]==100
    assert a.post("/api/login",json=CREDENTIALS).json()["tokens"]==70
    # Logout/login did not merge or grant another 100 Token.
    assert b.get("/api/session").json()["tokens"]==100


def test_quote_deadline_and_participant_lineage(env):
    c=Coordinator(FakeRunner());app.state.coordinator=c
    a=TestClient(app);a.get("/api/session").raise_for_status()
    with database() as db:
        lineage=db.execute("SELECT lineage FROM session_lineages WHERE token=?",(token_hash(a.cookies.get("scrap_session")),)).fetchone()[0]
    m=active_public(c,(lineage,"different"))
    q=m.latest["quote"];body={"pick":"A","stake":5,"odds":q["odds"]["A"],"tick":q["tick"]}
    assert a.post("/api/predictions/public",json=body).status_code==409
    a.post("/api/register",json=CREDENTIALS).raise_for_status()
    assert a.post("/api/predictions/public",json=body).status_code==409
    b=TestClient(app);b.get("/api/session")
    with database() as db:
        b_lineage=db.execute("SELECT lineage FROM session_lineages WHERE token=?",(token_hash(b.cookies.get("scrap_session")),)).fetchone()[0]
    c.viewing[b_lineage]=1
    m.deadline=time.monotonic()+2
    assert b.post("/api/predictions/public",json=body).status_code==409
    assert b.get("/api/session").json()["tokens"]==100


def test_guest_at_reserve_can_still_program_and_train(env):
    c=Coordinator(FakeRunner());app.state.coordinator=c
    client=TestClient(app);client.get("/api/session").raise_for_status()
    with database() as db:
        db.execute("UPDATE guest_wallets SET tokens=1")
    assert client.get("/api/session").json()["tokens"]==1
    payload={"code":PROGRAM,"weapons":["standard"]}
    assert client.post("/api/test",json=payload).status_code==200
    assert client.post("/api/training",json=payload).status_code==200
    assert client.post("/api/unlock/rapida").status_code==409


def test_reserve_purchase_guard_and_guest_promotion(env):
    c=Coordinator(FakeRunner());app.state.coordinator=c
    client=TestClient(app);client.get("/api/session").raise_for_status()
    with database() as db:
        db.execute("UPDATE guest_wallets SET tokens=20")
    assert client.post("/api/unlock/rapida").status_code==409
    assert client.get("/api/session").json()["tokens"]==20
    with database() as db:
        db.execute("UPDATE guest_wallets SET tokens=21")
    assert client.post("/api/unlock/rapida").raise_for_status().json()["tokens"]==1
    assert client.post("/api/unlock/rapida").raise_for_status().json()["tokens"]==1
    assert client.post("/api/cosmetics/strisce").status_code==409
    m=active_public(c)
    with database() as db:
        actor=db.execute("SELECT lineage FROM session_lineages WHERE token=?",
                        (token_hash(client.cookies.get("scrap_session")),)).fetchone()[0]
    c.viewing[actor]=1
    q=m.latest["quote"];body={"pick":"B","stake":1,"odds":q["odds"]["B"],"tick":q["tick"]}
    receipt=client.post("/api/predictions/public",json=body).raise_for_status().json()
    assert receipt["tokens"]==1 and receipt["prediction"]["paid"]==0
    assert client.post("/api/predictions/public",json=body).status_code==409
    result=client.post("/api/register",json=CREDENTIALS).raise_for_status().json()
    assert result["tokens"]==1 and "rapida" in result["weapons"]
    from server.economy import settle
    settle("public","B");settle("public","B")
    receipt=client.get("/api/predictions/public").raise_for_status().json()
    assert receipt["tokens"]==2 and receipt["prediction"]["payout"]==1
