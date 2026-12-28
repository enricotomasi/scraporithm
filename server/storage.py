from contextlib import contextmanager
import gzip
import json
import os
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
 id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
 points INTEGER NOT NULL DEFAULT 0, unlocked TEXT NOT NULL DEFAULT '["standard"]'
);
CREATE TABLE IF NOT EXISTS versions (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES profiles(id),
 name TEXT NOT NULL, code TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, guest TEXT NOT NULL, profile TEXT REFERENCES profiles(id),
 expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS replays (
 id TEXT PRIMARY KEY, payload BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
 owner TEXT NOT NULL REFERENCES profiles(id), match TEXT NOT NULL REFERENCES replays(id),
 seed TEXT NOT NULL, winner TEXT NOT NULL, created INTEGER NOT NULL, private_events BLOB NOT NULL,
 PRIMARY KEY (owner, match)
);
CREATE TABLE IF NOT EXISTS rewards (
 owner TEXT NOT NULL, opponent TEXT NOT NULL, day TEXT NOT NULL,
 PRIMARY KEY (owner, opponent, day)
);
"""


@contextmanager
def database():
    path = Path(os.getenv("SCRAP_DB", "data/scraporithm.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        from server.economy import migrate
        migrate(db)


def retain(match, players, replay, turns=None):
    profiles = {player.profile for player in players if player.profile}
    if not profiles:
        return
    from datetime import UTC, datetime
    now = datetime.now(UTC)
    with database() as db:
        shared = {**replay, "frames": [{**frame, "events": []} for frame in replay["frames"]]}
        db.execute("INSERT INTO replays VALUES (?, ?)", (match, pack(shared)))
        for owner in profiles:
            events = {
                index: visible for index, frame in enumerate(replay["frames"])
                if (visible := [event for event in frame["events"] if players[event["bot"]].profile == owner])
            }
            owned = [i for i, player in enumerate(players) if player.profile == owner]
            private = {"events": events, "sources": {i: players[i].code for i in owned},
                       "turns": {i: turns[i] for i in owned} if turns else {}}
            db.execute("INSERT INTO history VALUES (?, ?, ?, ?, ?, ?)",
                       (owner, match, str(replay["seed"]), replay["frames"][-1]["winner"],
                        int(now.timestamp()), pack(private)))
            db.execute("""DELETE FROM history WHERE owner = ? AND match IN
                       (SELECT match FROM history WHERE owner = ? ORDER BY created DESC, rowid DESC
                       LIMIT -1 OFFSET 10)""", (owner, owner))
        db.execute("DELETE FROM replays WHERE id NOT IN (SELECT match FROM history)")
        for i, player in enumerate(players):
            opponent = players[1 - i]
            if not player.profile or not opponent.profile or player.profile == opponent.profile:
                continue
            award = db.execute("INSERT OR IGNORE INTO rewards VALUES (?, ?, ?)",
                               (player.profile, opponent.profile, now.date().isoformat()))
            if award.rowcount:
                winner = replay["frames"][-1]["winner"]
                points = 3 if winner == "AB"[i] else 1
                db.execute("UPDATE profiles SET points = points + ? WHERE id = ?", (points, player.profile))

def pack(value):
    return gzip.compress(json.dumps(value, separators=(",", ":")).encode(), compresslevel=3)


def restore(saved):
    record = json.loads(gzip.decompress(saved["payload"]))
    private = json.loads(gzip.decompress(saved["private_events"]))
    # v0.1 stored only a mapping from frame indices to console events.
    for index, events in private.get("events", private).items():
        record["frames"][int(index)]["events"] = events
    record["sources"] = private.get("sources", {})
    for frame in record["frames"]:
        if "turn" not in frame:
            continue
        key = str(frame["turn"])
        debug = {slot: turns[key] for slot, turns in private.get("turns", {}).items() if key in turns}
        if debug:
            frame["debug"] = debug
    return record
