import asyncio
from collections import deque
from dataclasses import dataclass, field
import logging
import os
import secrets

from engine.game import Game, HZ, VERSION
from server.storage import retain

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Player:
    identity: str
    profile: str | None
    code: str
    weapons: tuple[str, ...]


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

    def publish(self, frame):
        self.latest = {**frame, "phase": self.phase}
        self.changed.set()
        self.changed = asyncio.Event()

    def frame_for(self, identity, frame):
        events = [event for event in frame["events"] if self.players[event["bot"]].identity == identity]
        return {**frame, "events": events}


class Coordinator:
    def __init__(self, sandbox):
        self.sandbox = sandbox
        self.duration = max(1, min(180, int(os.getenv("SCRAP_DURATION", "150"))))
        self.interval = max(1, min(15, int(os.getenv("SCRAP_DECISION_TICKS", "5"))))
        self.countdown = max(0, min(5, int(os.getenv("SCRAP_COUNTDOWN", "5"))))
        self.waiting = {}
        self.jobs = deque()
        self.matches = {}
        self.current = {}
        self.work = asyncio.Event()

    def prune(self):
        now = asyncio.get_running_loop().time()
        for identity, (_, expiry) in list(self.waiting.items()):
            if expiry < now:
                self.waiting.pop(identity)
        finished = [key for key, match in self.matches.items() if match.finished_at is not None]
        for key in finished[:-4]:
            self.matches[key].replay = None
        for key in finished:
            match = self.matches[key]
            if now - match.finished_at > 600:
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
        self.work.set()
        return match.id

    async def worker(self):
        while True:
            await self.work.wait()
            while self.jobs:
                match = self.jobs.popleft()
                try:
                    await self.play(match)
                except Exception:
                    LOGGER.exception("Match failed: %s", match.id)
                    match.phase = "errore"
                    match.publish({**(match.latest or {}), "events": []})
                finally:
                    match.finished_at = asyncio.get_running_loop().time()
                    self.prune()
            self.work.clear()

    async def play(self, match):
        game = Game(match.seed, [p.weapons for p in match.players], self.duration)
        match.arena = game.map
        frames = [game.frame()]
        match.phase = "conto alla rovescia"
        for remaining in range(self.countdown, 0, -1):
            match.publish({**frames[0], "countdown": remaining})
            await asyncio.sleep(1)
        match.phase = "in corso"
        match.publish(frames[0])
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        errors = [0, 0]
        events = []
        while game.winner is None:
            if game.tick % self.interval == 0:
                game.sensors = [game.observe(i) for i in range(2)]
                for i, player in enumerate(match.players):
                    bot = game.bots[i]
                    result = await asyncio.to_thread(
                        self.sandbox.decide, player.code, game.sensors[i], bot.memory)
                    if "error" in result:
                        errors[i] += 1
                        bot.move = 0
                        bot.action = "turno saltato"
                    else:
                        errors[i] = 0
                        bot.memory = result["memory"]
                        game.apply(i, result["actions"])
                    if result.get("error") or result.get("log"):
                        events.append({"bot": i, "message": result.get("error") or result["log"]})
                if max(errors) >= 8:
                    game.winner = "pareggio" if errors[0] == errors[1] else "B" if errors[0] > errors[1] else "A"
            if game.winner is None:
                game.step()
            if game.tick % 2 == 0 or game.winner:
                frames.append(game.frame(events))
                events.clear()
                if not game.winner:
                    match.publish(frames[-1])
            deadline = max(deadline + 1 / HZ, loop.time())
            await asyncio.sleep(max(0, deadline - loop.time()))
        replay = {"id": match.id, "engine": VERSION, "hz": HZ, "seed": match.seed,
                  "arena": game.map, "frames": frames}
        if any(player.profile for player in match.players):
            await asyncio.to_thread(retain, match.id, match.players, replay)
        match.replay = replay
        match.phase = "conclusa"
        match.publish(frames[-1])
