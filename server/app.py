from contextlib import asynccontextmanager, contextmanager, suppress
import asyncio
import hashlib
import json
import logging
import os
import secrets
import time
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from engine.game import Game
from runner.process import Runner
from server.bots import BOTS, LEGACY_LEVELS, SIMPLE
from server.matches import Coordinator, Player
from server.storage import database, initialize, restore

COOKIE = "scrap_session"
TTL = 7 * 86400
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
LOG = logging.getLogger(__name__)
AUTH_SLOTS = BoundedSemaphore(2)


@asynccontextmanager
async def lifespan(app):
    initialize()
    runner = None
    try:
        runner = await asyncio.to_thread(Runner)
    except (OSError, RuntimeError):
        LOG.exception("Runner WASI non disponibile")
    app.state.coordinator = Coordinator(runner)
    task = asyncio.create_task(app.state.coordinator.worker())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        if runner:
            runner.close()


app = FastAPI(title="Scraporithm", version="0.3.0", lifespan=lifespan)


def same_origin(request):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Origine non consentita")


@app.middleware("http")
async def protect(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        try:
            same_origin(request)
        except HTTPException as error:
            return Response(status_code=error.status_code)
        length = request.headers.get("content-length")
        if length and (not length.isdecimal() or int(length) > 100_000):
            return Response(status_code=413)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 100_000:
                return Response(status_code=413)
        request._body = bytes(body)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session(request):
    token = request.cookies.get(COOKIE, "")
    if len(token) != 64:
        return None
    with database() as db:
        return db.execute("""SELECT * FROM sessions WHERE token = ? AND expires > ?""",
                          (token_hash(token), int(time.time()))).fetchone()


def identity(row):
    return (row["profile"] or row["guest"]) if row else None


def require(request, profile=False):
    row = session(request)
    if row is None or (profile and not row["profile"]):
        raise HTTPException(401, "Sessione richiesta")
    return row


def issue(request, response, profile=None):
    token, guest = secrets.token_hex(32), secrets.token_hex(16)
    now = int(time.time())
    with database() as db:
        db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
        if old := request.cookies.get(COOKIE):
            db.execute("DELETE FROM sessions WHERE token = ?", (token_hash(old),))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (token_hash(token), guest, profile, now + TTL))
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="strict",
                        secure=os.getenv("SCRAP_SECURE_COOKIES") == "1")


def user(profile):
    if not profile:
        return {"name": None, "points": 0, "weapons": ["standard"]}
    with database() as db:
        row = db.execute("SELECT * FROM profiles WHERE id = ?", (profile,)).fetchone()
    return {"name": row["name"], "points": row["points"], "weapons": json.loads(row["unlocked"])}


class Credentials(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,24}$")
    password: str = Field(min_length=10, max_length=128)


class Loadout(BaseModel):
    debug: bool = False
    code: str = Field(min_length=1, max_length=12000)
    weapons: list[str] = Field(default_factory=lambda: ["standard"], min_length=1, max_length=2)


class Training(Loadout):
    opponent: str = "facile"
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class Version(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    code: str = Field(min_length=1, max_length=12000)


@app.get("/api/session")
def get_session(request: Request, response: Response):
    row = session(request)
    if not row:
        issue(request, response)
    return {**user(row["profile"] if row else None), "example": SIMPLE,
            "runner": request.app.state.coordinator.sandbox is not None}


@contextmanager
def hashing_slot():
    if not AUTH_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Troppi accessi simultanei")
    try:
        yield
    finally:
        AUTH_SLOTS.release()


@app.post("/api/register")
def register(data: Credentials, request: Request, response: Response):
    profile = secrets.token_hex(16)
    name = data.name.lower()
    with hashing_slot():
        password = HASHER.hash(data.password)
    with database() as db:
        created = db.execute("INSERT OR IGNORE INTO profiles (id,name,password) VALUES (?,?,?)",
                             (profile, name, password))
        if not created.rowcount:
            raise HTTPException(409, "Nome già in uso")
    issue(request, response, profile)
    return user(profile)


@app.post("/api/login")
def login(data: Credentials, request: Request, response: Response):
    with database() as db:
        row = db.execute("SELECT * FROM profiles WHERE name = ?", (data.name.lower(),)).fetchone()
    if row:
        try:
            with hashing_slot():
                HASHER.verify(row["password"], data.password)
            issue(request, response, row["id"])
            return user(row["id"])
        except VerificationError:
            pass
    raise HTTPException(401, "Credenziali non valide")


@app.post("/api/logout")
def logout(request: Request, response: Response):
    issue(request, response)
    return user(None)


@app.post("/api/unlock/{weapon}")
def unlock(weapon: str, request: Request):
    profile = require(request, True)["profile"]
    prices = {"rapida": 3, "pesante": 6}
    if weapon not in prices:
        raise HTTPException(404, "Arma sconosciuta")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM profiles WHERE id = ?", (profile,)).fetchone()
        unlocked = json.loads(row["unlocked"])
        if weapon not in unlocked:
            if row["points"] < prices[weapon]:
                raise HTTPException(409, "Punti insufficienti")
            unlocked.append(weapon)
            db.execute("UPDATE profiles SET points = points - ?, unlocked = ? WHERE id = ?",
                       (prices[weapon], json.dumps(unlocked), profile))
    return user(profile)


@app.get("/api/versions")
def versions(request: Request):
    profile = require(request, True)["profile"]
    with database() as db:
        return [dict(row) for row in db.execute(
            "SELECT id,name,code FROM versions WHERE owner=? ORDER BY created DESC,rowid DESC", (profile,))]


@app.post("/api/versions")
def save_version(data: Version, request: Request):
    profile = require(request, True)["profile"]
    key = secrets.token_hex(12)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM versions WHERE owner=?", (profile,)).fetchone()[0] >= 100:
            raise HTTPException(409, "Limite di 100 versioni")
        db.execute("INSERT INTO versions VALUES (?,?,?,?,?)",
                   (key, profile, data.name, data.code, int(time.time())))
    return {"id": key}


def prepare(request, data):
    row = require(request)
    coordinator = request.app.state.coordinator
    if coordinator.sandbox is None:
        raise HTTPException(503, "Runner WASI non disponibile")
    if coordinator.busy(identity(row)):
        raise HTTPException(409, "Hai già una partita")
    if len(coordinator.jobs) >= 16:
        raise HTTPException(503, "Coda battaglie piena")
    owned = user(row["profile"])["weapons"]
    if len(set(data.weapons)) != len(data.weapons) or any(w not in owned for w in data.weapons):
        raise HTTPException(422, "Equipaggiamento non disponibile")
    return coordinator, Player(identity(row), row["profile"], data.code, tuple(data.weapons), data.debug)


@app.post("/api/test")
async def test_bot(data: Loadout, request: Request):
    coordinator, player = prepare(request, data)
    if len(coordinator.jobs) >= 16 or request.app.state.testing:
        raise HTTPException(429, "Runner occupato")
    request.app.state.testing = True
    try:
        state = Game(1, [player.weapons, ("standard",)]).observe(0)
        return await asyncio.to_thread(coordinator.sandbox.decide, player.code, state, {}, player.debug)
    finally:
        request.app.state.testing = False


app.state.testing = False


@app.post("/api/training")
async def training(data: Training, request: Request):
    coordinator, player = prepare(request, data)
    code = BOTS.get(LEGACY_LEVELS.get(data.opponent, data.opponent))
    comparison = code is None and player.profile is not None
    if comparison:
        with database() as db:
            row = db.execute("SELECT code FROM versions WHERE id=? AND owner=?",
                             (data.opponent, player.profile)).fetchone()
        code = row["code"] if row else None
    if code is None:
        raise HTTPException(404, "Avversario sconosciuto")
    opponent = Player(player.identity if comparison else "",
                      player.profile if comparison else None, code, ("standard",), comparison and player.debug)
    return {"match": coordinator.create((player, opponent), "allenamento", data.seed)}


@app.post("/api/queue")
async def join(data: Loadout, request: Request):
    coordinator, player = prepare(request, data)
    if player.identity in coordinator.waiting:
        raise HTTPException(409, "Sei già in coda")
    return {"match": coordinator.queue(player)}


@app.delete("/api/queue")
async def leave(request: Request):
    request.app.state.coordinator.waiting.pop(identity(require(request)), None)
    return {"queued": False}


@app.get("/api/lobby")
async def lobby(request: Request):
    who = identity(require(request))
    coordinator = request.app.state.coordinator
    coordinator.prune()
    return {"queued": who in coordinator.waiting, "current": coordinator.current.get(who),
            "matches": [{"id": m.id, "phase": m.phase} for m in coordinator.matches.values()
                        if m.mode == "online" and m.finished_at is None and m.arena]}


@app.get("/api/history")
def history(request: Request):
    profile = require(request, True)["profile"]
    with database() as db:
        return [dict(row) for row in db.execute(
            "SELECT match,seed,winner,created FROM history WHERE owner=? ORDER BY created DESC,rowid DESC",
            (profile,))]


@app.get("/api/replay/{key}")
async def replay(key: str, request: Request):
    row = require(request)
    match = request.app.state.coordinator.matches.get(key)
    who = identity(row)
    if match and match.replay and any(p.identity == who for p in match.players):
        return match.replay_for(who)
    with database() as db:
        saved = db.execute("""SELECT payload, private_events FROM replays JOIN history ON replays.id=history.match
                           WHERE id=? AND owner=?""", (key, row["profile"])).fetchone()
    if not saved:
        raise HTTPException(404, "Replay non disponibile")
    return await asyncio.to_thread(restore, saved)


@app.post("/api/debug/{key}/{slot}")
async def toggle_debug(key: str, slot: int, enabled: bool, request: Request):
    who = identity(require(request))
    match = request.app.state.coordinator.matches.get(key)
    if not match or slot not in match.owned(who):
        raise HTTPException(404, "Robot non disponibile")
    if match.finished_at is not None:
        raise HTTPException(409, "Partita conclusa")
    match.tracing[slot] = enabled
    return {"enabled": enabled}


@app.websocket("/ws/{key}")
async def watch(socket: WebSocket, key: str):
    try:
        same_origin(socket)
    except HTTPException:
        await socket.close(1008)
        return
    row = session(socket)
    who = identity(row)
    match = socket.app.state.coordinator.matches.get(key)
    if not who or not match or (match.mode != "online" and not any(p.identity == who for p in match.players)):
        await socket.close(1008)
        return
    await socket.accept()
    async def stream():
        first = True
        while True:
            changed = match.changed
            frame = match.latest or {"events": [], "phase": match.phase}
            packet = {"seed": match.seed, "frame": match.frame_for(who, frame)}
            private = packet["frame"].get("debug") or packet["frame"]["events"]
            if (first or private) and identity(session(socket)) != who:
                return
            if first or match.arena is None:
                packet["sources"] = match.sources(who)
            if first or frame["phase"] != "in corso":
                packet["arena"] = match.arena
            packet["tracing"] = {i: match.tracing[i] for i in match.owned(who)}
            first = match.arena is None
            await asyncio.wait_for(socket.send_json(packet), timeout=5)
            if frame["phase"] in ("conclusa", "errore"):
                return
            await changed.wait()

    async def disconnect():
        while (await socket.receive())["type"] != "websocket.disconnect":
            pass

    tasks = [asyncio.create_task(stream()), asyncio.create_task(disconnect())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        with suppress(RuntimeError, WebSocketDisconnect):
            await socket.close()
