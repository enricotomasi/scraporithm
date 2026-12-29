import asyncio
from collections import deque
from dataclasses import dataclass, field
import logging
import os
import secrets
from typing import Callable

from engine.game import DEFAULT_DURATION, Game, HZ, VERSION
from server.storage import retain
from server.economy import quote, settle, award_match
from server.exhibition import CPU_PROGRAMS

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Player:
    identity: str
    profile: str | None
    code: str
    weapons: tuple[str, ...]
    debug: bool = False
    label: str = ""
    skin: str = "standard"
    actor: str = ""
    human_name: str | None = None


@dataclass
class Match:
    id: str
    players: tuple[Player, Player]
    seed: int
    mode: str
    phase: str = "in attesa"
    latest: dict | None = None
    arena: dict | None = None
    finished_at: float | None = None
    replay: dict | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    canceled: asyncio.Event = field(default_factory=asyncio.Event)
    accepting: bool = False
    deadline: float | None = None
    notify: Callable | None = None
    spectators: dict[str,int] = field(default_factory=dict)

    @property
    def public(self):
        return self.mode in ("online", "esibizione")

    @property
    def labels(self):
        return [p.label or "Robot "+"AB"[i] for i,p in enumerate(self.players)]

    @property
    def human_names(self):
        return [p.human_name for p in self.players]

    tracing: list[bool] = field(init=False)
    turns: list[dict] = field(default_factory=lambda: [{}, {}])

    def __post_init__(self):
        self.tracing = [p.debug for p in self.players]

    def owned(self, identity):
        return [i for i, p in enumerate(self.players) if identity and p.identity == identity]

    def participant(self,identity,actor):
        return bool(self.owned(identity)) or bool(actor and any(p.actor==actor for p in self.players))

    def sources(self, identity):
        return {i: self.players[i].code for i in self.owned(identity)}

    def replay_for(self, identity):
        frames = [self.frame_for(identity, frame) for frame in self.replay["frames"]]
        return {**self.replay, "frames": frames, "sources": self.sources(identity)}

    def publish(self, frame):
        self.latest = {**frame, "phase": self.phase}
        if self.public and frame.get("bots"):
            current=quote(frame)
            if current:
                current["open"] = current["open"] and self.accepting and not self.canceled.is_set()
                self.latest["quote"] = current
        self.changed.set()
        self.changed = asyncio.Event()
        if self.notify: self.notify()

    def frame_for(self, identity, frame):
        events = [event for event in frame["events"] if self.players[event["bot"]].identity == identity]
        visible = {**frame, "events": events}
        turn = frame.get("turn")
        debug = {i: self.turns[i][turn] for i in self.owned(identity) if turn in self.turns[i]}
        if debug:
            visible["debug"] = debug
        return visible


class Coordinator:
    def __init__(self, sandbox):
        self.sandbox = sandbox
        self.duration = max(1, min(180, int(os.getenv("SCRAP_DURATION", str(DEFAULT_DURATION)))))
        self.interval = max(1, min(15, int(os.getenv("SCRAP_DECISION_TICKS", "5"))))
        self.countdown = max(0, min(5, int(os.getenv("SCRAP_COUNTDOWN", "5"))))
        self.waiting = {}
        self.jobs = deque()
        self.matches = {}
        self.current = {}
        self.work = asyncio.Event()
        self.live_changed = asyncio.Event()
        self.active = None
        self.viewers = 0
        self.viewing: dict[str,int] = {}
        self.max_viewers = 64
        self.exhibition_duration=max(12,min(90,int(os.getenv("SCRAP_EXHIBITION_DURATION","60"))))

    def bump_live(self):
        self.live_changed.set()
        self.live_changed = asyncio.Event()

    def subscribe(self,actor=""):
        if self.viewers >= self.max_viewers: return False
        self.viewers += 1
        if actor:self.viewing[actor]=self.viewing.get(actor,0)+1
        self.work.set()
        self.bump_live()
        return True

    def unsubscribe(self,actor=""):
        self.viewers = max(0,self.viewers-1)
        if actor and actor in self.viewing:
            if self.viewing[actor]<=1:self.viewing.pop(actor,None)
            else:self.viewing[actor]-=1
        if not self.viewers and self.active and self.active.mode=="esibizione":
            self.active.canceled.set()
            self.active.accepting=False
        self.work.set()
        self.bump_live()

    def public_match(self):
        return self.active if self.active and self.active.public else None

    def spectator_present(self,match,actor):
        return bool(actor and (self.viewing.get(actor,0) or match.spectators.get(actor,0)))

    def exhibition(self):
        names = secrets.SystemRandom().sample(list(CPU_PROGRAMS),2)
        players=tuple(Player("",None,CPU_PROGRAMS[name],("standard",),label=name) for name in names)
        return Match(secrets.token_hex(12),players,secrets.randbits(32),"esibizione",notify=self.bump_live)

    def prune(self):
        now = asyncio.get_running_loop().time()
        for identity, (_, expiry) in list(self.waiting.items()):
            if expiry < now:
                self.waiting.pop(identity)
        finished = [key for key, match in self.matches.items() if match.finished_at is not None]
        for key in finished[:-4]:
            self.matches[key].replay = None
            self.matches[key].turns = [{}, {}]
        for key in finished:
            match = self.matches[key]
            if now - match.finished_at > 600 or key in finished[:-32]:
                del self.matches[key]
                for player in match.players:
                    if self.current.get(player.identity) == key:
                        self.current.pop(player.identity)

    def busy(self, identity):
        self.prune()
        match = self.matches.get(self.current.get(identity))
        return match is not None and match.finished_at is None

    def queue(self, player):
        self.prune()
        for identity, (opponent, _) in list(self.waiting.items()):
            if identity != player.identity:
                self.waiting.pop(identity)
                self.waiting.pop(player.identity, None)
                return self.create((opponent, player), "online")
        self.waiting[player.identity] = (player, asyncio.get_running_loop().time() + 1800)
        return None

    def create(self, players, mode, seed=None):
        match = Match(secrets.token_hex(12), players, seed if seed is not None else secrets.randbits(32), mode)
        self.matches[match.id] = match
        for player in players:
            if player.identity:
                self.current[player.identity] = match.id
                self.waiting.pop(player.identity, None)
        self.jobs.append(match)
        if self.active and self.active.mode=="esibizione":
            self.active.canceled.set()
            self.active.accepting=False
        self.work.set()
        return match.id

    async def worker(self):
        while True:
            await self.work.wait()
            self.work.clear()
            while self.jobs or (self.viewers and self.sandbox):
                if self.jobs:
                    match=self.jobs.popleft()
                    if match.public: match.notify=self.bump_live
                else:
                    match=self.exhibition()
                    self.matches[match.id]=match
                self.active=match
                self.bump_live()
                try:
                    await self.play(match)
                except asyncio.CancelledError:
                    match.accepting=False
                    if match.public: settle(match.id)
                    raise
                except Exception:
                    LOGGER.exception("Match failed: %s",match.id)
                    match.accepting=False
                    if match.public:
                        await asyncio.to_thread(settle,match.id)
                    match.phase="errore"
                    match.publish({**(match.latest or {}),"events":[]})
                finally:
                    match.finished_at=asyncio.get_running_loop().time()
                    self.prune()
                # Brief display of public result; any queued human match wins priority.
                if match.public and self.viewers and not self.jobs and not match.canceled.is_set():
                    self.work.clear()
                    try:
                        await asyncio.wait_for(self.work.wait(),timeout=3)
                    except TimeoutError:
                        pass
                self.active=None
                # Exhibitions never accumulate replay/trace state in memory.
                if match.mode=="esibizione":
                    self.matches.pop(match.id,None)
                self.bump_live()
                self.work.clear()

    async def cancel_exhibition(self,match):
        match.accepting=False
        await asyncio.to_thread(settle,match.id)
        match.phase="annullata"
        match.publish({**(match.latest or {}),"events":[],"winner":None,"quote":None})

    async def play(self, match):
        duration = self.exhibition_duration if match.mode=="esibizione" else self.duration
        game = Game(match.seed, [p.weapons for p in match.players], duration)
        for bot,player in zip(game.bots,match.players):
            bot.skin=player.skin
        match.arena = game.map
        frames = [game.frame()]
        match.phase = "conto alla rovescia"
        for remaining in range(self.countdown, 0, -1):
            match.publish({**frames[0], "countdown": remaining})
            try:
                await asyncio.wait_for(match.canceled.wait(),timeout=1)
                await self.cancel_exhibition(match)
                return
            except TimeoutError:
                pass
        if match.canceled.is_set():
            await self.cancel_exhibition(match)
            return
        match.phase = "in corso"
        loop=asyncio.get_running_loop()
        started=loop.time()
        ends_at=started+duration
        match.deadline=ends_at
        match.accepting=match.public
        match.publish(frames[0])
        errors = [0, 0]
        events = []
        while game.winner is None:
            if match.canceled.is_set():
                await self.cancel_exhibition(match)
                return
            # The simulation is fixed-step, but a slow guest must not extend
            # the real duration of an arena indefinitely. No incomplete round
            # is applied when the deadline expires while awaiting both robots.
            if loop.time() >= ends_at:
                game.timeout()
                frames.append(game.frame(events))
                break
            decision = game.tick % self.interval == 0
            if decision:
                turn = game.tick
                tracing = match.tracing.copy()
                game.sensors = [game.observe(i) for i in range(2)]
                try:
                    async with asyncio.timeout_at(ends_at):
                        results = []
                        for i, player in enumerate(match.players):
                            if match.canceled.is_set(): break
                            results.append(await asyncio.to_thread(
                                self.sandbox.decide, player.code, game.sensors[i], game.bots[i].memory, tracing[i]))
                except TimeoutError:
                    game.timeout()
                    frames.append(game.frame(events))
                    break
                if match.canceled.is_set():
                    await self.cancel_exhibition(match)
                    return
                if loop.time() >= ends_at:
                    game.timeout()
                    frames.append(game.frame(events))
                    break
                for i, result in enumerate(results):
                    bot = game.bots[i]
                    if tracing[i]:
                        match.turns[i][turn] = {key: result[key] for key in ("actions", "trace", "error")
                                                if key in result}
                    if "error" in result:
                        errors[i] += 1
                        bot.move = 0
                        bot.action = "attesa"
                        bot.moves = []
                    else:
                        errors[i] = 0
                        bot.memory = result["memory"]
                        game.apply(i, result["actions"])
                    if result.get("error") or result.get("log"):
                        events.append({"bot": i, "message": result.get("error") or result["log"]})
                if max(errors) >= 8:
                    game.winner = "pareggio" if errors[0] == errors[1] else "B" if errors[0] > errors[1] else "A"
                    game.finish_reason = "errore_script"
            if game.winner is None:
                game.step()
            if decision or game.tick % 2 == 0 or game.winner:
                frame = game.frame(events)
                if not game.winner:
                    frame["time"] = min(frame["time"], max(0, round(ends_at - loop.time(), 1)))
                if decision:
                    frame["turn"] = turn
                frames.append(frame)
                events.clear()
                if not game.winner:
                    match.publish(frames[-1])
            if game.winner:
                match.accepting=False
                break
            deadline = started + game.tick / HZ
            await asyncio.sleep(max(0, min(deadline, ends_at) - loop.time()))
        match.accepting=False
        replay = {"id": match.id, "engine": VERSION, "hz": HZ, "seed": match.seed,
                  "arena": game.map, "frames": frames, "human_names": match.human_names}
        if any(player.profile for player in match.players):
            await asyncio.to_thread(retain, match.id, match.players, replay, match.turns)
        if match.mode!="esibizione" and game.tick>=150:
            await asyncio.to_thread(award_match,match.id,match.players,replay,match.mode)
        if match.public:
            await asyncio.to_thread(settle,match.id,game.winner if game.finish_reason!="errore_script" else None)
        if match.mode!="esibizione":
            match.replay = replay
        match.phase = "conclusa"
        match.publish(frames[-1])
