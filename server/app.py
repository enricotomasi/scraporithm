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

from engine.game import Game, VERSION
from runner.process import Runner
from server.bots import BOTS, LEGACY_LEVELS, SIMPLE
from server.matches import Coordinator, Player
from server.storage import database, initialize, restore
from server.economy import (START_TOKENS, MAX_STAKE, MIN_CLOCK, MIN_BALANCE, WEAPON_PRICES, COSMETIC_PRICES,
                            accept, prediction, recover_pending, wallet, prune_guests)

COOKIE = "scrap_session"
TTL = 7 * 86400
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
LOG = logging.getLogger(__name__)
AUTH_SLOTS = BoundedSemaphore(2)


@asynccontextmanager
async def lifespan(app):
    initialize()
    recover_pending()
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


app = FastAPI(title="Scraporithm", version=VERSION, lifespan=lifespan)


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
        return db.execute("""SELECT s.*,COALESCE(l.lineage,s.guest) AS lineage
                              FROM sessions s LEFT JOIN session_lineages l ON s.token=l.token
                              WHERE s.token=? AND s.expires>?""",(token_hash(token),int(time.time()))).fetchone()


def identity(row):
    return (row["profile"] or row["guest"]) if row else None


def require(request, profile=False):
    row = session(request)
    if row is None or (profile and not row["profile"]):
        raise HTTPException(401, "Sessione richiesta")
    return row


def issue(request,response,profile=None,lineage=None,deny_pending_guest=False):
    token,guest=secrets.token_hex(32),secrets.token_hex(16)
    now=int(time.time())
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM sessions WHERE expires<=?",(now,))
        if old:=request.cookies.get(COOKIE):
            row=db.execute("""SELECT COALESCE(l.lineage,s.guest) AS lineage,s.guest,s.profile FROM sessions s
                              LEFT JOIN session_lineages l ON l.token=s.token WHERE s.token=?""",(token_hash(old),)).fetchone()
            lineage=lineage or (row["lineage"] if row else None)
            if deny_pending_guest and row and not row["profile"] and db.execute(
                "SELECT 1 FROM predictions WHERE owner=? AND status='pending'",(row["guest"],)).fetchone():
                raise HTTPException(409,"Attendi il risultato del pronostico ospite")
            db.execute("DELETE FROM sessions WHERE token=?",(token_hash(old),))
        if not profile and db.execute("SELECT COUNT(*) FROM sessions WHERE profile IS NULL").fetchone()[0]>=2000:
            raise HTTPException(503,"Troppi ospiti contemporanei")
        lineage=lineage or guest
        db.execute("INSERT INTO sessions(token,guest,profile,expires) VALUES(?,?,?,?)",(token_hash(token),guest,profile,now+TTL))
        db.execute("INSERT INTO session_lineages(token,lineage) VALUES(?,?)",(token_hash(token),lineage))
        if not profile: db.execute("INSERT INTO guest_wallets(id) VALUES(?)",(guest,))
        prune_guests(db)
    response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite="strict",
                        secure=os.getenv("SCRAP_SECURE_COOKIES")=="1")
    return guest


def user(profile,guest=None):
    if not profile and not guest:
        return {"name":None,"points":0,"tokens":0,"weapons":["standard"],"cosmetics":["standard"]}
    with database() as db:
        if profile:
            row=db.execute("SELECT * FROM profiles WHERE id=?",(profile,)).fetchone()
        else:
            row=db.execute("SELECT * FROM guest_wallets WHERE id=?",(guest,)).fetchone()
    if not row:raise HTTPException(401,"Sessione scaduta")
    return {"name":row["name"] if profile else None,"points":row["points"] if profile else 0,
            "tokens":row["tokens"],"weapons":json.loads(row["unlocked"]),"cosmetics":json.loads(row["cosmetics"])}


class Credentials(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,24}$")
    password: str = Field(min_length=10, max_length=128)


class Loadout(BaseModel):
    debug: bool = False
    code: str = Field(min_length=1, max_length=12000)
    weapons: list[str] = Field(default_factory=lambda: ["standard"], min_length=1, max_length=2)
    skin: str = "standard"


class Training(Loadout):
    opponent: str = "facile"
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


class Prediction(BaseModel):
    pick: str = Field(pattern=r"^[AB]$")
    stake: int = Field(strict=True,ge=1,le=MAX_STAKE)
    odds: int = Field(strict=True,ge=100,le=400)
    tick: int = Field(strict=True,ge=0)


class Version(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    code: str = Field(min_length=1, max_length=12000)


@app.get("/api/session")
async def get_session(request: Request, response: Response):
    row = session(request)
    guest=issue(request,response) if not row else row["guest"]
    return {**user(row["profile"] if row else None,guest), "example": SIMPLE,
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
async def register(data:Credentials,request:Request,response:Response):
    old=session(request)
    if old and old["profile"]:
        raise HTTPException(409,"Sei già registrato")
    if old is None and request.cookies.get(COOKIE):
        raise HTTPException(401,"Sessione ospite scaduta: ricarica la pagina")
    def hash_password():
        with hashing_slot():return HASHER.hash(data.password)
    password=await asyncio.to_thread(hash_password)
    if old:
        c=request.app.state.coordinator
        current=c.matches.get(c.current.get(old["guest"]))
        if (current and current.finished_at is None) or old["guest"] in c.waiting:
            raise HTTPException(409,"Completa la tua partita o esci dalla coda prima di registrarti")
    profile=secrets.token_hex(16)
    name=data.name.lower()
    lineage=old["lineage"] if old else None
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if old:
            # One-time promotion: check the exact active anonymous session again
            # inside the same transaction that moves wallet and pending forecasts.
            current=db.execute("SELECT * FROM sessions WHERE token=? AND expires>? AND profile IS NULL",
                               (token_hash(request.cookies[COOKIE]),int(time.time()))).fetchone()
            if not current or current["guest"]!=old["guest"]:
                raise HTTPException(409,"Sessione ospite già utilizzata")
            _,guest=wallet(db,old["guest"])
            created=db.execute("INSERT OR IGNORE INTO profiles(id,name,password,tokens,unlocked,cosmetics) VALUES(?,?,?,?,?,?)",
                               (profile,name,password,guest["tokens"],guest["unlocked"],guest["cosmetics"]))
        else:
            created=db.execute("INSERT OR IGNORE INTO profiles(id,name,password) VALUES(?,?,?)",(profile,name,password))
        if not created.rowcount:raise HTTPException(409,"Nome già in uso")
        if old:
            db.execute("UPDATE predictions SET owner=? WHERE owner=?",(profile,old["guest"]))
            db.execute("UPDATE token_rewards SET owner=? WHERE owner=?",(profile,old["guest"]))
            db.execute("UPDATE token_rewards SET opponent=? WHERE opponent=?",(profile,old["guest"]))
            db.execute("DELETE FROM guest_wallets WHERE id=?",(old["guest"],))
            db.execute("DELETE FROM sessions WHERE token=?",(token_hash(request.cookies[COOKIE]),))
    issue(request,response,profile,lineage)
    return user(profile)


@app.post("/api/login")
async def login(data: Credentials, request: Request, response: Response):
    old=session(request)
    with database() as db:
        if old and not old["profile"] and db.execute("SELECT 1 FROM predictions WHERE owner=? AND status='pending'",(old["guest"],)).fetchone():
            raise HTTPException(409,"Attendi il risultato del pronostico ospite prima di accedere a un profilo esistente")
        row = db.execute("SELECT * FROM profiles WHERE name = ?", (data.name.lower(),)).fetchone()
    if row:
        try:
            def verify_password():
                with hashing_slot(): return HASHER.verify(row["password"],data.password)
            await asyncio.to_thread(verify_password)
            issue(request,response,row["id"],deny_pending_guest=True)
            return user(row["id"])
        except VerificationError:
            pass
    raise HTTPException(401, "Credenziali non valide")


@app.post("/api/logout")
async def logout(request: Request, response: Response):
    guest=issue(request,response,deny_pending_guest=True)
    return user(None,guest)


def unlock_item(request, key, prices, column):
    row=require(request)
    owner=identity(row)
    if key not in prices:
        raise HTTPException(404,"Componente sconosciuto")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        table,account=wallet(db,owner)
        owned=json.loads(account[column])
        if key not in owned:
            if account["tokens"]-prices[key]<MIN_BALANCE:
                raise HTTPException(409,"Token insufficienti: l’ultimo Token è protetto")
            owned.append(key)
            if not db.execute(f"UPDATE {table} SET tokens=tokens-?, {column}=? WHERE id=? AND tokens-?>=?",
                              (prices[key],json.dumps(owned),owner,prices[key],MIN_BALANCE)).rowcount:
                raise HTTPException(409,"Token insufficienti")
    return user(row["profile"],row["guest"])


@app.post("/api/unlock/{weapon}")
async def unlock(weapon: str,request:Request):
    return unlock_item(request,weapon,WEAPON_PRICES,"unlocked")


@app.post("/api/cosmetics/{skin}")
async def unlock_cosmetic(skin:str,request:Request):
    return unlock_item(request,skin,COSMETIC_PRICES,"cosmetics")


@app.get("/api/predictions/{key}")
async def get_prediction(key:str,request:Request):
    row=require(request)
    try:return prediction(identity(row),key)
    except ValueError:raise HTTPException(401,"Sessione scaduta")


@app.post("/api/predictions/{key}")
async def place_prediction(key:str,data:Prediction,request:Request):
    row=require(request)
    coordinator=request.app.state.coordinator
    match=coordinator.public_match()
    if not match or match.id!=key or not match.accepting or match.canceled.is_set() or match.participant(identity(row),row["lineage"]):
        raise HTTPException(409,"Pronostico non disponibile")
    if not coordinator.spectator_present(match,row["lineage"] or row["guest"]):
        raise HTTPException(409,"Collegati alla diretta per pronosticare")
    q=(match.latest or {}).get("quote")
    if not q or not q["open"] or match.phase!="in corso" or match.deadline is None or match.deadline-asyncio.get_running_loop().time()<=MIN_CLOCK:
        raise HTTPException(409,"Pronostici chiusi")
    # Quote validation and the atomic debit run within this event-loop turn:
    # settlement cannot interleave between the authoritative check and debit.
    if not q["tick"]-45<=data.tick<=q["tick"] or q["odds"][data.pick]!=data.odds:
        raise HTTPException(409,"Quota cambiata: riprova")
    try:
        return accept(identity(row),key,data.pick,data.stake,data.odds,q["tick"])
    except ValueError as error:
        raise HTTPException(409,str(error))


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
    profile=user(row["profile"],row["guest"])
    owned=profile["weapons"]
    if len(set(data.weapons)) != len(data.weapons) or any(w not in owned for w in data.weapons) or data.skin not in profile["cosmetics"]:
        raise HTTPException(422, "Equipaggiamento non disponibile")
    return coordinator, Player(identity(row),row["profile"],data.code,tuple(data.weapons),data.debug,skin=data.skin,actor=row["lineage"] or row["guest"], human_name=profile["name"] or "Ospite")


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
                      player.profile if comparison else None, code, ("standard",), comparison and player.debug,
                      human_name=player.human_name if comparison else None)
    return {"match": coordinator.create((player, opponent), "allenamento", data.seed)}


@app.post("/api/queue")
async def join(data: Loadout, request: Request):
    coordinator, player = prepare(request, data)
    if player.identity in coordinator.waiting:
        raise HTTPException(409, "Sei già in coda")
    if len(coordinator.waiting)>=64:
        raise HTTPException(429,"Coda piena")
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
            "spectators":coordinator.viewers,
            "live_mode":coordinator.public_match().mode if coordinator.public_match() else None,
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


@app.websocket("/ws/live")
async def live(socket:WebSocket):
    try:
        same_origin(socket)
    except HTTPException:
        await socket.close(1008)
        return
    row=session(socket)
    who=identity(row)
    coordinator=socket.app.state.coordinator
    actor=(row["lineage"] or row["guest"]) if row else ""
    if not who or not coordinator.subscribe(actor):
        await socket.close(1008)
        return
    try:
        await socket.accept()
        async def stream():
            last=None
            while True:
                changed=coordinator.live_changed
                match=coordinator.public_match()
                if match is None:
                    packet={"match":None,"idle":"Arena in attesa; gli allenamenti privati hanno priorità"}
                else:
                    frame=match.latest or {"events":[],"phase":match.phase}
                    # This is the PUBLIC stream: no source, logs, variables or owner trace.
                    public={**frame,"events":[]}
                    public.pop("debug",None)
                    packet={"match":match.id,"mode":match.mode,"labels":match.labels,"human_names":match.human_names,"participant":match.participant(who,row["lineage"] or row["guest"]),
                            "seed":match.seed,"frame":public}
                    if last!=match.id or match.arena is None or frame["phase"]!="in corso":
                        packet["arena"]=match.arena
                    last=match.id if match.arena is not None else None
                if match is None: last=None
                # A session invalidation is checked on every new match and periodically
                # when idle to prevent a stale authenticated socket.
                await asyncio.wait_for(socket.send_json(packet),timeout=5)
                try:
                    await asyncio.wait_for(changed.wait(),timeout=20)
                except TimeoutError:
                    if identity(session(socket))!=who:return
        async def disconnect():
            while (await socket.receive())["type"]!="websocket.disconnect": pass
        tasks=[asyncio.create_task(stream()),asyncio.create_task(disconnect())]
        try:
            await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
    finally:
        coordinator.unsubscribe(actor)
        with suppress(RuntimeError,WebSocketDisconnect):
            await socket.close()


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
    actor=row["lineage"] or row["guest"]
    spectator=match.public and not match.participant(who,actor)
    if spectator and sum(match.spectators.values())>=64:
        await socket.close(1008)
        return
    await socket.accept()
    if spectator:match.spectators[actor]=match.spectators.get(actor,0)+1
    async def stream():
        first = True
        while True:
            changed = match.changed
            frame = match.latest or {"events": [], "phase": match.phase}
            packet = {"seed":match.seed,"frame":match.frame_for(who,frame),"match":match.id,"mode":match.mode,"labels":match.labels,"human_names":match.human_names,"participant":match.participant(who,row["lineage"] or row["guest"])}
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
        if spectator:
            if match.spectators.get(actor,0)<=1:match.spectators.pop(actor,None)
            else:match.spectators[actor]-=1
        with suppress(RuntimeError, WebSocketDisconnect):
            await socket.close()
