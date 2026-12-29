"""Public names are the registered nickname or Ospite, never a private ID."""
from fastapi.testclient import TestClient

from engine.game import Game
from server.app import app
from server.matches import Coordinator, Match, Player
from server.storage import initialize, retain, database, restore


class FakeRunner:
    def decide(self, code, state, memory, debug=False):
        return {"actions":{"move":"fermo"}, "memory":{}}


def test_public_guest_and_registered_names(tmp_path, monkeypatch):
    monkeypatch.setenv("SCRAP_DB", str(tmp_path / "names.sqlite3"))
    monkeypatch.setenv("SCRAP_SECURE_COOKIES", "0")
    initialize()
    coordinator = Coordinator(FakeRunner())
    app.state.coordinator = coordinator
    payload = {"code": "def turno(robot): robot.muovi('fermo')", "weapons": ["standard"]}
    guest, named, viewer = (TestClient(app) for _ in range(3))
    for client in (guest, named, viewer):
        client.get("/api/session").raise_for_status()
    named.post("/api/register", json={"name":"pilota_alpha", "password":"password-test-123"}).raise_for_status()
    assert guest.post("/api/queue", json=payload).raise_for_status().json()["match"] is None
    key = named.post("/api/queue", json=payload).raise_for_status().json()["match"]
    match = coordinator.matches[key]
    assert match.human_names == ["Ospite", "pilota_alpha"]
    game = Game(8, [p.weapons for p in match.players], 1)
    match.phase = "in corso"
    match.arena = game.map
    match.publish(game.frame())
    coordinator.active = match
    with viewer.websocket_connect("/ws/live") as ws:
        packet = ws.receive_json()
        assert packet["human_names"] == ["Ospite", "pilota_alpha"]
        assert "sources" not in packet and "debug" not in packet["frame"]
        assert all(p.identity not in packet["human_names"] for p in match.players)
    cpu = coordinator.exhibition()
    assert cpu.human_names == [None, None]
    # The replay metadata is public display information, even in storage.
    game.winner = "A"
    replay = {"id": key, "seed": 8, "frames": [game.frame()],
              "human_names": match.human_names}
    retain(key, match.players, replay)
    with database() as db:
        row = db.execute("SELECT payload, private_events FROM replays JOIN history ON id=match WHERE id=?", (key,)).fetchone()
        assert restore(row)["human_names"] == ["Ospite", "pilota_alpha"]
