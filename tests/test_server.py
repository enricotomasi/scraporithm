import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import pytest
from websockets.sync.client import connect

from engine.game import Game
from server.bots import SIMPLE
from server.matches import Player
from server.storage import database, initialize, retain

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = {"code": SIMPLE, "weapons": ["standard"]}


@pytest.fixture
def live(tmp_path):
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "SCRAP_DB": str(tmp_path / "test.sqlite3"), "SCRAP_DURATION": "3",
           "SCRAP_COUNTDOWN": "1", "SCRAP_SECURE_COOKIES": "0"}
    with (tmp_path / "server.log").open("w+") as log:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app",
                                    "--host", "127.0.0.1", "--port", str(port)],
                                   cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            with httpx.Client(base_url=url, trust_env=False) as client:
                for _ in range(250):
                    if process.poll() is not None:
                        break
                    try:
                        response = client.get("/api/session")
                        assert response.json()["runner"]
                        break
                    except httpx.ConnectError:
                        time.sleep(0.1)
                else:
                    pytest.fail("API non raggiungibile")
            assert process.poll() is None
            yield url
        finally:
            process.terminate()
            process.wait(15)


def register(client, name):
    return client.post("/api/register", json={"name": name, "password": "password-test-123"}).raise_for_status()


def stream(client, url, key):
    cookie = client.cookies.get("scrap_session")
    return connect(url.replace("http:", "ws:") + "/ws/" + key,
                   origin=url, proxy=None, additional_headers={"Cookie": f"scrap_session={cookie}"})


def finish(channel):
    packets = []
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        packet = json.loads(channel.recv(timeout=10))
        packets.append(packet)
        if packet["frame"]["phase"] == "conclusa":
            assert packet["frame"]["winner"] in ("A", "B", "pareggio")
            return packets
    pytest.fail("Partita non conclusa")


def test_training_multiplayer_spectator_replay_and_privacy(live):
    with (httpx.Client(base_url=live, trust_env=False) as a,
          httpx.Client(base_url=live, trust_env=False) as b,
          httpx.Client(base_url=live, trust_env=False) as spectator):
        register(a, "robot_a")
        register(b, "robot_b")
        spectator.get("/api/session").raise_for_status()
        version = a.post("/api/versions", json={"name": "Prima versione", "code": SIMPLE}).raise_for_status().json()
        assert a.get("/api/versions").json()[0]["id"] == version["id"]
        assert b.get("/api/versions").json() == []
        assert b.post("/api/training", json={**PROGRAM, "opponent": version["id"]}).status_code == 404
        assert spectator.post("/api/test", json={**PROGRAM, "weapons": ["pesante"]}).status_code == 422
        assert a.post("/api/test", json={**PROGRAM, "code": "def turno(robot): robot.salta()"}).json()["actions"]["jump"]
        assert a.post("/api/test", json=PROGRAM, headers={"Origin": "https://example.test"}).status_code == 403
        private = {**PROGRAM, "code": SIMPLE + '\n    print("privato-a")\n', "seed": 42}
        training = a.post("/api/training", json=private).raise_for_status().json()["match"]
        with stream(a, live, training) as channel:
            packets = finish(channel)
        assert all(packet["human_names"] == ["robot_a", None] for packet in packets)
        initial = next(packet["frame"]["bots"][0]["x"] for packet in packets if packet["arena"])
        assert packets[-1]["frame"]["bots"][0]["x"] != initial
        stored = a.get(f"/api/replay/{training}").raise_for_status().json()
        assert stored["seed"] == 42 and stored["frames"][-1]["winner"]
        assert stored["human_names"] == ["robot_a", None]
        assert any(frame["events"] for frame in stored["frames"])
        assert b.get(f"/api/replay/{training}").status_code == 404
        assert a.post("/api/queue", json=private).raise_for_status().json()["match"] is None
        assert a.delete("/api/queue").raise_for_status().json()["queued"] is False
        a.post("/api/queue", json=private).raise_for_status()
        online = b.post("/api/queue", json=PROGRAM).raise_for_status().json()["match"]
        assert a.get("/api/lobby").raise_for_status().json()["current"] == online
        with stream(spectator, live, online) as channel:
            first = json.loads(channel.recv(timeout=10))
            assert first["frame"]["phase"] in ("in attesa", "conto alla rovescia", "in corso")
        with stream(spectator, live, online) as channel:
            public = finish(channel)
        assert all(not packet["frame"]["events"] for packet in public)
        assert all(packet["human_names"] == ["robot_a", "robot_b"] for packet in public)
        assert a.get(f"/api/replay/{online}").json()["frames"][-1]["winner"] == public[-1]["frame"]["winner"]
        assert a.get(f"/api/replay/{online}").json()["human_names"] == ["robot_a", "robot_b"]
        assert all(not frame["events"] for frame in b.get(f"/api/replay/{online}").json()["frames"])
        assert len(a.get("/api/history").json()) == 2
        a.post("/api/logout").raise_for_status()
        assert a.get("/api/history").status_code == 401
        a.post("/api/login", json={"name": "robot_a", "password": "password-test-123"}).raise_for_status()
        assert len(a.get("/api/history").json()) == 2


def test_history_limit_and_shared_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("SCRAP_DB", str(tmp_path / "history.sqlite3"))
    initialize()
    with database() as db:
        db.executemany("INSERT INTO profiles(id,name,password) VALUES (?,?,?)",
                       [(key, key, "unused") for key in ("owner_a", "owner_b")])
    a = Player("owner_a", "owner_a", SIMPLE, ("standard",))
    b = Player("owner_b", "owner_b", SIMPLE, ("standard",))
    game = Game(1, [a.weapons, b.weapons])
    game.winner = "A"
    replay = {"seed": 1, "frames": [game.frame()]}
    for index in range(11):
        retain(str(index), (a, b), replay)
    with database() as db:
        assert db.execute("SELECT COUNT(*) FROM replays").fetchone()[0] == 10
        assert db.execute("SELECT COUNT(*) FROM history WHERE owner='owner_a'").fetchone()[0] == 10
        assert db.execute("SELECT points FROM profiles WHERE id='owner_a'").fetchone()[0] == 3
        assert db.execute("SELECT points FROM profiles WHERE id='owner_b'").fetchone()[0] == 1


@pytest.mark.parametrize("debug", [False, True])
def test_private_live_and_replay(live, debug):
    with (httpx.Client(base_url=live, trust_env=False) as a,
          httpx.Client(base_url=live, trust_env=False) as b,
          httpx.Client(base_url=live, trust_env=False) as spectator):
        register(a, "trace_a")
        register(b, "trace_b")
        spectator.get("/api/session").raise_for_status()
        def program(tag):
            return {"debug": debug, "code": f"""def turno(robot):
    local_{tag} = "private_{tag}"
    robot.memoria["secret"] = "hidden_{tag}"
    robot.salta()
    print("console_{tag}")
"""}
        a.post("/api/queue", json=program("alpha")).raise_for_status()
        key = b.post("/api/queue", json=program("beta")).raise_for_status().json()["match"]
        assert spectator.post(f"/api/debug/{key}/0?enabled=true").status_code == 404
        assert b.post(f"/api/debug/{key}/0?enabled=true").status_code == 404
        with stream(a, live, key) as ca, stream(b, live, key) as cb, stream(spectator, live, key) as cs:
            packets_a, packets_b, public = finish(ca), finish(cb), finish(cs)
        assert not any(word in json.dumps(public) for word in ("alpha", "beta", '"debug"', '"memory"'))
        assert spectator.get(f"/api/replay/{key}").status_code == 404
        for client, packets, slot, own, other in (
            (a, packets_a, "0", "alpha", "beta"), (b, packets_b, "1", "beta", "alpha")
        ):
            assert other not in json.dumps(packets)
            assert packets[0]["sources"] == {slot: program(own)["code"]}
            assert any("debug" in packet["frame"] for packet in packets) == debug
            client.post("/api/versions", json={"name": "new", "code": "def turno(robot): pass"}).raise_for_status()
            record = client.get(f"/api/replay/{key}").raise_for_status().json()
            assert other not in json.dumps(record)
            assert record["sources"] == packets[0]["sources"]
            turns = [f for f in record["frames"] if "turn" in f]
            # A slow machine can reach the real-time deadline before
            # tick 90. Every completed turn must still be recorded.
            final = record["frames"][-1]
            assert final["finish_reason"] == "tempo_scaduto" and 0 < final["tick"] <= 90
            assert [f["turn"] for f in turns] == list(range(0, final["tick"], 5))
            assert all(("debug" in f) == debug for f in turns)
            if debug:
                for frame in turns:
                    trace = frame["debug"][slot]["trace"]
                    assert trace["locals"]["turno"]["local_" + own] == "private_" + own
                    assert trace["lines"][-1][0] == 5


def test_private_storage_and_legacy(tmp_path, monkeypatch):
    from server.storage import pack, restore
    monkeypatch.setenv("SCRAP_DB", str(tmp_path / "old.sqlite3"))
    initialize()
    players = tuple(Player(tag, tag, "source_" + tag, ("standard",), True) for tag in ("alpha", "beta"))
    with database() as db:
        db.executemany("INSERT INTO profiles(id,name,password) VALUES (?,?,?)",
                       [(p.identity, p.identity, "unused") for p in players])
    frame = {"turn": 0, "winner": "A", "events": [{"bot": 0, "message": "alpha"}]}
    retain("shared", players, {"seed": 3, "frames": [frame]},
           [{0: {"error": "alpha"}}, {0: {"error": "beta"}}])
    import gzip
    with database() as db:
        rows = db.execute("SELECT payload, private_events FROM replays JOIN history ON id=match ORDER BY owner").fetchall()
        assert len(rows) == 2
        for row, tag, other in zip(rows, ("alpha", "beta"), ("beta", "alpha")):
            assert tag not in gzip.decompress(row["payload"]).decode()
            result = restore(row)
            assert other not in json.dumps(result)
            assert tag in json.dumps(result["frames"][0]["debug"])
    legacy = restore({"payload": pack({"frames": [{"events": []}]}),
                      "private_events": pack({"0": [{"bot": 0, "message": "legacy"}]})})
    assert legacy["frames"][0]["events"][0]["message"] == "legacy"
    assert not legacy["sources"] and "debug" not in legacy["frames"][0]


def test_training_privacy_and_version_comparison(live):
    from server.bots import BOTS

    with httpx.Client(base_url=live, trust_env=False) as client:
        register(client, "tester")
        example = client.get("/api/session").json()["example"]
        assert example == SIMPLE
        code = "def turno(robot):\n    robot.scudo()"
        version = client.post("/api/versions", json={"name": "difesa", "code": code}).raise_for_status().json()
        for opponent in ("difficile", version["id"]):
            data = {**PROGRAM, "debug": True, "opponent": opponent, "seed": 8}
            key = client.post("/api/training", json=data).raise_for_status().json()["match"]
            with stream(client, live, key) as channel:
                packets = finish(channel)
            saved = client.get("/api/replay/" + key).raise_for_status().json()
            sources = {"0": example}
            if opponent == version["id"]:
                sources["1"] = code
            assert packets[0]["sources"] == saved["sources"] == sources
            assert BOTS["difficile"] not in saved["sources"].values()
            for frame in [p["frame"] for p in packets] + saved["frames"]:
                if "turn" in frame:
                    assert set(frame["debug"]) == set(sources)
                    assert all("memory" not in data and "error" not in data
                               for data in frame["debug"].values())
        assert client.get("/api/versions").json()[0]["code"] == code


def test_real_time_limit_does_not_wait_for_slow_guest(monkeypatch):
    import asyncio
    from server.matches import Coordinator, Match

    class SlowGuest:
        def decide(self, code, state, memory, debug):
            if code == "slow":
                time.sleep(1.6)
            return {"actions": {"move": "destra"}, "memory": {"called": True}}

    monkeypatch.setenv("SCRAP_COUNTDOWN", "0")
    monkeypatch.setenv("SCRAP_DURATION", "1")
    coordinator = Coordinator(SlowGuest())

    async def run():
        match = Match("slow-match", (
            Player("one", None, "fast", ("standard",)),
            Player("two", None, "slow", ("standard",)),
        ), 1291577648, "training")
        started = time.monotonic()
        await coordinator.play(match)
        assert time.monotonic() - started < 1.4
        assert match.phase == "conclusa"
        final = match.replay["frames"][-1]
        assert final["winner"] == "pareggio" and final["finish_reason"] == "tempo_scaduto"
        assert final["time"] == 0
        # Both decisions must complete before applying either one.
        assert final["tick"] == 0
        assert all(bot["action"] == "attesa" for bot in final["bots"])
    asyncio.run(run())


def test_public_live_exhibition_guest_forecast_and_priority(live):
    with (httpx.Client(base_url=live,trust_env=False) as spectator,
          httpx.Client(base_url=live,trust_env=False) as human):
        assert spectator.get("/api/session").json()["tokens"]==100
        human.get("/api/session").raise_for_status()
        with stream(spectator,live,"live") as channel:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                packet=json.loads(channel.recv(timeout=10))
                if packet.get("frame",{}).get("quote",{}).get("open"):
                    break
            else:pytest.fail("CPU exhibition quote unavailable")
            assert packet["mode"]=="esibizione" and len(set(packet["labels"]))==2
            assert "sources" not in packet and "debug" not in packet["frame"]
            key=packet["match"];q=packet["frame"]["quote"]
            body={"pick":"A","stake":5,"odds":q["odds"]["A"],"tick":q["tick"]}
            assert spectator.post(f"/api/predictions/{key}",json=body).raise_for_status().json()["tokens"]==95
            human_key=human.post("/api/training",json=PROGRAM).raise_for_status().json()["match"]
            with stream(human,live,human_key) as own:
                finish(own)
            report=spectator.get(f"/api/predictions/{key}").raise_for_status().json()
            assert report["tokens"]==100 and report["prediction"]["status"]=="refunded"
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            status=spectator.get("/api/lobby").raise_for_status().json()
            if status["spectators"]==0 and status["live_mode"] is None:break
            time.sleep(.1)
        else:pytest.fail("CPU exhibition continued after last spectator disconnected")
