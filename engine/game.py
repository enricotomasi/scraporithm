"""Authoritative fixed-step simulation. Coordinates use pixels and positive y down."""
from dataclasses import dataclass, field
import math
import random

WIDTH, HEIGHT = 960, 440
FLOOR = 406
HZ = 30
VERSION = "0.1.0"
SIGHT = 420
RADIUS = 12

# Damage, energy, cooldown in simulation ticks, projectile speed.
WEAPONS = {
    "standard": (12, 9, 15, 15),
    "rapida": (5, 5, 7, 17),
    "pesante": (25, 23, 33, 12),
}


def arena(seed):
    rng = random.Random(seed)
    blocks = [[0, FLOOR, WIDTH, HEIGHT - FLOOR]]
    for x, y, w, h in (
        (rng.randrange(140, 180), rng.randrange(326, 350), rng.randrange(100, 145), 12),
        (rng.randrange(260, 304), rng.randrange(255, 280), rng.randrange(84, 125), 12),
        (rng.randrange(365, 402), FLOOR - rng.randrange(24, 42), rng.randrange(18, 30), 42),
    ):
        h = min(h, FLOOR - y)
        blocks.extend(([x, y, w, h], [WIDTH - x - w, y, w, h]))
    blocks.append([435, rng.randrange(188, 205), 90, 12])
    return {"blocks": blocks, "chargers": [[103, FLOOR - RADIUS], [857, FLOOR - RADIUS]],
            "spawns": [[64, FLOOR - RADIUS], [896, FLOOR - RADIUS]]}


def intersects(x, y, block):
    bx, by, w, h = block
    return bx - RADIUS < x < bx + w + RADIUS and by - RADIUS < y < by + h + RADIUS


def ray(ax, ay, bx, by, block):
    """Segment versus rectangle using a slab intersection."""
    x, y, w, h = block
    start, end = 0.0, 1.0
    for origin, delta, low, high in ((ax, bx - ax, x, x + w), (ay, by - ay, y, y + h)):
        if delta == 0:
            if not low <= origin <= high:
                return False
            continue
        a, b = sorted(((low - origin) / delta, (high - origin) / delta))
        start, end = max(start, a), min(end, b)
        if start > end:
            return False
    return True


@dataclass
class Bot:
    x: float
    y: float
    facing: int
    weapons: tuple
    hp: int = 100
    energy: float = 100
    shield: int = 0
    cooldown: int = 0
    slot: int = 0
    move: int = 0
    vy: float = 0
    grounded: bool = True
    action: str = "attesa"
    memory: dict = field(default_factory=dict)


class Game:
    def __init__(self, seed, loadouts, duration=150):
        self.map = arena(seed)
        self.seed = seed
        self.bots = [
            Bot(*spawn, 1 if i == 0 else -1, tuple(loadout))
            for i, (spawn, loadout) in enumerate(zip(self.map["spawns"], loadouts, strict=True))
        ]
        for bot in self.bots:
            if not 1 <= len(bot.weapons) <= 2 or len(set(bot.weapons)) != len(bot.weapons):
                raise ValueError("Equipaggiamento non valido")
            if any(weapon not in WEAPONS for weapon in bot.weapons):
                raise ValueError("Arma sconosciuta")
        self.tick = 0
        self.end = round(duration * HZ)
        self.winner = None
        self.bullets = []
        self.sensors = [self.observe(i) for i in range(2)]

    def observe(self, i):
        bot, enemy = self.bots[i], self.bots[1 - i]
        blocks = self.map["blocks"]
        # The floor is a continuous surface. Local geometry is sampled by rays.
        hits = []
        for angle in range(-90, 91, 6):
            dx = bot.facing * math.cos(math.radians(angle))
            dy = math.sin(math.radians(angle))
            for distance in range(8, SIGHT + 1, 8):
                x, y = bot.x + dx * distance, bot.y + dy * distance
                if any(bx <= x <= bx + w and by <= y <= by + h for bx, by, w, h in blocks):
                    hits.append([round(x, 1), round(y, 1), True])
                    break
            else:
                hits.append([round(bot.x + dx * SIGHT, 1), round(bot.y + dy * SIGHT, 1), False])
        visible = (
            (enemy.x - bot.x) * bot.facing >= 0
            and math.hypot(enemy.x - bot.x, enemy.y - bot.y) <= SIGHT
            and not any(ray(bot.x, bot.y, enemy.x, enemy.y, block) for block in blocks)
        )
        scan = {"visibile": visible, "ostacoli": [hit[:2] for hit in hits if hit[2]], "raggi": hits}
        if visible:
            scan.update(x=round(enemy.x, 2), y=round(enemy.y, 2))
        return {"x": round(bot.x, 2), "y": round(bot.y, 2), "energia": round(bot.energy, 2),
                "integrita": bot.hp, "scudo_attivo": bot.shield, "arma": bot.weapons[bot.slot],
                "cooldown": bot.cooldown, "scan": scan}

    def apply(self, i, actions):
        bot = self.bots[i]
        move = actions.get("move")
        if isinstance(move, str) and move in ("sinistra", "destra", "fermo"):
            bot.move = {"sinistra": -1, "destra": 1, "fermo": 0}[move]
            if bot.move:
                bot.facing = bot.move
        bot.action = "movimento" if bot.move else "attesa"
        slot = actions.get("slot")
        if type(slot) is int and 0 <= slot < len(bot.weapons):
            bot.slot = slot
        if actions.get("jump") is True and bot.grounded and bot.energy >= 4:
            bot.vy, bot.energy, bot.grounded = -12.5, bot.energy - 4, False
            bot.action = "salto"
        if actions.get("shield") is True and not bot.shield and bot.energy >= 12:
            bot.energy -= 12
            bot.shield = 18
            bot.action = "scudo"
        aim = actions.get("aim")
        dx, dy = bot.facing, 0
        if isinstance(aim, list) and len(aim) == 2 and all(
            type(value) in (int, float) and -2000 <= value <= 2000 for value in aim
        ):
            dx, dy = aim[0] - bot.x, aim[1] - bot.y
            if dx:
                bot.facing = 1 if dx > 0 else -1
        damage, cost, cooldown, speed = WEAPONS[bot.weapons[bot.slot]]
        if actions.get("fire") is True and bot.cooldown == 0 and not bot.shield and bot.energy >= cost:
            length = math.hypot(dx, dy)
            if length:
                bot.energy -= cost
                bot.cooldown = cooldown
                bot.action = "fuoco"
                self.bullets.append([bot.x, bot.y, dx / length * speed, dy / length * speed, i, damage])

    def step(self):
        blocks = self.map["blocks"]
        for bot in self.bots:
            x = max(RADIUS, min(WIDTH - RADIUS, bot.x + bot.move * 4))
            if not any(intersects(x, bot.y, block) for block in blocks):
                bot.x = x
            bot.vy = min(14, bot.vy + 0.78)
            y = max(RADIUS, bot.y + bot.vy)
            colliding = [block for block in blocks if intersects(bot.x, y, block)]
            bot.grounded = bool(colliding and bot.vy > 0)
            if colliding:
                bot.y = min(b[1] for b in colliding) - RADIUS if bot.grounded else max(b[1] + b[3] for b in colliding) + RADIUS
                bot.vy = 0
            else:
                bot.y = y
            bonus = 0.6 if any(math.hypot(bot.x - x, bot.y - y) < 27
                               for x, y in self.map["chargers"]) else 0
            bot.energy = min(100, bot.energy + 0.18 + bonus)
            bot.cooldown = max(0, bot.cooldown - 1)
            bot.shield = max(0, bot.shield - 1)
        remaining = []
        for x, y, dx, dy, owner, damage in self.bullets:
            nx, ny = x + dx, y + dy
            if not (0 <= nx <= WIDTH and 0 <= ny <= HEIGHT):
                continue
            if any(ray(x, y, nx, ny, block) for block in blocks):
                continue
            enemy = self.bots[1 - owner]
            if ray(x, y, nx, ny, [enemy.x - RADIUS, enemy.y - RADIUS, 24, 24]):
                enemy.hp = max(0, enemy.hp - (max(1, damage // 3) if enemy.shield else damage))
            else:
                remaining.append([nx, ny, dx, dy, owner, damage])
        self.bullets = remaining
        self.tick += 1
        a, b = [bot.hp for bot in self.bots]
        if self.tick >= self.end or min(a, b) == 0:
            self.winner = "A" if a > b else "B" if b > a else "pareggio"

    def frame(self, events=()):
        bots = []
        for bot in self.bots:
            bots.append({"x": round(bot.x, 2), "y": round(bot.y, 2),
                         "hp": bot.hp, "energy": round(bot.energy, 1), "shield": bot.shield,
                         "weapons": bot.weapons, "slot": bot.slot, "cooldown": bot.cooldown,
                         "action": bot.action, "facing": bot.facing})
        return {"tick": self.tick, "time": max(0, round((self.end - self.tick) / HZ, 1)),
                "bots": bots, "sensors": self.sensors,
                "bullets": [[round(x, 1), round(y, 1), owner] for x, y, _, _, owner, _ in self.bullets],
                "events": list(events), "winner": self.winner}
