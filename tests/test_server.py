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
        initial = next(packet["frame"]["bots"][0]["x"] for packet in packets if packet["arena"])
        assert packets[-1]["frame"]["bots"][0]["x"] != initial
        stored = a.get(f"/api/replay/{training}").raise_for_status().json()
        assert stored["seed"] == 42 and stored["frames"][-1]["winner"]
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
        assert a.get(f"/api/replay/{online}").json()["frames"][-1]["winner"] == public[-1]["frame"]["winner"]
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
