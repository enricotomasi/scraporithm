"""Authoritative fixed-step simulation. Coordinates use pixels and positive y down."""
from dataclasses import dataclass, field
import math
import random

WIDTH, HEIGHT = 960, 440
FLOOR = 406
HZ = 30
VERSION = "0.6.0"
DEFAULT_DURATION = 150
SIGHT = 420
RADIUS = 12

# Damage, energy, cooldown in simulation ticks, projectile speed.
WEAPONS = {
    "standard": (12, 9, 30, 15),
    "rapida": (5, 5, 18, 17),
    "pesante": (25, 23, 54, 12),
}


# Unarmed close combat is intentionally weaker than even the lightest gun.
MELEE_DAMAGE, MELEE_COST, MELEE_COOLDOWN, MELEE_REACH = 4, 3, 15, 32
CONTACT_DAMAGE = 2
CONTACT_RELEASE = 2 * RADIUS + 4


def arm_reaches(bot, enemy, blocks):
    dx, dy = enemy.x - bot.x, enemy.y - bot.y
    return (dx * bot.facing > 0 and abs(dy) <= RADIUS
            and math.hypot(dx, dy) <= MELEE_REACH
            and not any(ray(bot.x, bot.y, enemy.x, enemy.y, block) for block in blocks))


THEMES = ("fabbrica", "deposito", "laboratorio", "centrale")


def layout(rng, theme):
    # Three ascending tiers with space below for the ground route.
    first = rng.randrange(124, 153, 4)
    left = []
    x, y = first, FLOOR
    for _ in range(2):
        width = rng.randrange(80, 105, 4)
        y -= rng.randrange(69, 82)
        left.append([x, y, width, rng.randrange(10, 15)])
        x += width + rng.randrange(40, 57, 4)
    gap = rng.choice((0, 32, 48, 64)) if x <= 396 else 0
    span = WIDTH - 2 * x
    bridge = [x, y - rng.randrange(67, 82), (span - gap) // 2 if gap else span, 14]
    cover_x = rng.randrange(max(first + left[0][2] + 68, 308), 357, 4)
    height = rng.randrange(29, 55)
    left.append([cover_x, FLOOR - height, rng.randrange(20, 45, 4), height])
    if rng.choice((True, False)):
        height = rng.randrange(37, 61)
        left.append([440, FLOOR - height, 24, height])
    blocks = [[0, FLOOR, WIDTH, HEIGHT - FLOOR], bridge]
    for x, y, width, height in left:
        blocks.extend(([x, y, width, height], [WIDTH - x - width, y, width, height]))
    if gap:
        blocks.append([WIDTH - bridge[0] - bridge[2], bridge[1], bridge[2], bridge[3]])
    pad = rng.randrange(94, 115)
    chargers = [[pad, FLOOR - RADIUS], [WIDTH - pad, FLOOR - RADIUS]]
    if not gap:
        chargers.append([WIDTH // 2, bridge[1] - RADIUS])
    return {"theme": theme, "blocks": blocks, "chargers": chargers,
            "spawns": [[64, FLOOR - RADIUS], [896, FLOOR - RADIUS]]}


def arena(seed):
    rng = random.Random(seed)
    theme = rng.choice(THEMES)
    for _ in range(64):
        candidate = layout(rng, theme)
        if traversable(candidate):
            return candidate
    raise ValueError("Nessuna arena percorribile")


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
    melee_cooldown: int = 0
    melee_pending: bool = False
    slot: int = 0
    move: int = 0
    vy: float = 0
    grounded: bool = True
    action: str = "attesa"
    memory: dict = field(default_factory=dict)
    moves: list = field(default_factory=list)
    skin: str = "standard"


def jump(bot):
    bot.vy, bot.energy, bot.grounded = -12.5, bot.energy - 4, False


def move_body(bot, blocks):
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


def walk_to(bot, blocks, target, leap=False):
    if leap:
        if not bot.grounded or bot.energy < 4:
            return False
        jump(bot)
    for _ in range(120):
        bot.move = 1 if bot.x < target else 0
        move_body(bot, blocks)
        if bot.x >= target and bot.grounded:
            return True
    return False


def traversable(candidate):
    """Drive two independent bots across the same solids as the simulation."""
    blocks = candidate["blocks"]
    start, finish = candidate["spawns"]
    if any(intersects(*point, block) for point in (start, finish) for block in blocks):
        return False
    low = Bot(*start, 1, ("standard",))
    high = Bot(*start, 1, ("standard",))
    bridge, first, second = blocks[1], blocks[2], blocks[4]
    # Walk under the first tier. One long jump clears each mirrored set of covers.
    split = bridge[0] + bridge[2] < WIDTH // 2
    covers = blocks[6:-1] if split else blocks[6:]
    for group in (covers[::2], list(reversed(covers[1::2]))):
        for x, _, width, _ in group:
            if low.x >= x + width:
                continue
            if not walk_to(low, blocks, max(low.x, x - 40)):
                return False
            if not walk_to(low, blocks, x + width + 16, leap=True):
                return False
    if not walk_to(low, blocks, finish[0]) or low.y != finish[1]:
        return False
    # Each landing proves the corresponding mirrored tier is reachable too.
    for x, y, width, _ in (first, second, bridge):
        if not walk_to(high, blocks, x - 60):
            return False
        if not walk_to(high, blocks, x + 20, leap=True) or high.y != y - RADIUS:
            return False
    if split:
        if not walk_to(high, blocks, bridge[0] + bridge[2] - 12):
            return False
        if not walk_to(high, blocks, blocks[-1][0] + 16, leap=True) or high.y != bridge[1] - RADIUS:
            return False
    return walk_to(high, blocks, finish[0]) and high.y == finish[1]


class Game:
    def __init__(self, seed, loadouts, duration=DEFAULT_DURATION):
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
        self.finish_reason = None
        self.bullets = []
        self.combat = []
        self.in_contact = False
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
        def visible(x, y):
            return ((x - bot.x) * bot.facing >= 0
                    and math.hypot(x - bot.x, y - bot.y) <= SIGHT
                    and not any(ray(bot.x, bot.y, x, y, block) for block in blocks))

        front_x, _, solid = hits[len(hits) // 2]
        scan = {"visibile": visible(enemy.x, enemy.y),
                "a_portata": arm_reaches(bot, enemy, blocks),
                "ostacoli": [hit[:2] for hit in hits if hit[2]], "raggi": hits,
                "distanza_ostacolo": abs(front_x - bot.x) if solid else None,
                "ricariche": [pad for pad in self.map["chargers"] if visible(*pad)]}
        if scan["visibile"]:
            scan.update(x=round(enemy.x, 2), y=round(enemy.y, 2))
        return {"x": round(bot.x, 2), "y": round(bot.y, 2), "energia": round(bot.energy, 2),
                "integrita": bot.hp, "scudo_attivo": bot.shield, "arma": bot.weapons[bot.slot],
                "a_terra": bot.grounded, "direzione": bot.facing,
                "casuale": random.Random((self.seed << 32) + self.tick).random(),
                "in_ricarica": self.charging(bot), "cooldown": bot.cooldown,
                "melee_cooldown": bot.melee_cooldown, "scan": scan}

    def charging(self, bot):
        return any(math.hypot(bot.x - x, bot.y - y) < 27 for x, y in self.map["chargers"])

    def apply(self, i, actions):
        bot = self.bots[i]
        move = actions.get("move")
        if isinstance(move, str) and move in ("sinistra", "destra", "fermo"):
            bot.move = {"sinistra": -1, "destra": 1, "fermo": 0}[move]
            if bot.move:
                bot.facing = bot.move
        bot.action = "movimento" if bot.move else "attesa"
        bot.moves = ["destra" if bot.move > 0 else "sinistra"] if bot.move else []
        slot = actions.get("slot")
        if type(slot) is int and 0 <= slot < len(bot.weapons):
            bot.slot = slot
        if actions.get("jump") is True and bot.grounded and bot.energy >= 4:
            jump(bot)
            bot.action = "salto"
            bot.moves.append(bot.action)
        if actions.get("shield") is True and not bot.shield and bot.energy >= 12:
            bot.energy -= 12
            bot.shield = 18
            bot.action = "scudo"
            bot.moves.append(bot.action)
        aim = actions.get("aim")
        dx, dy = bot.facing, 0
        if isinstance(aim, list) and len(aim) == 2 and all(
            type(value) in (int, float) and -2000 <= value <= 2000 for value in aim
        ):
            dx, dy = aim[0] - bot.x, aim[1] - bot.y
            if dx:
                bot.facing = 1 if dx > 0 else -1
        # A turn can request one kind of attack. Resolve melee after both
        # intentions (including shields) have been applied, without A/B bias.
        bot.melee_pending = (actions.get("melee") is True and not bot.shield
                             and bot.melee_cooldown == 0 and bot.energy >= MELEE_COST and bot.hp > 0)
        if actions.get("melee") is True:
            return
        damage, cost, cooldown, speed = WEAPONS[bot.weapons[bot.slot]]
        if actions.get("fire") is True and bot.hp > 0 and bot.cooldown == 0 and not bot.shield and bot.energy >= cost:
            length = math.hypot(dx, dy)
            if length:
                bot.energy -= cost
                bot.cooldown = cooldown
                bot.action = "fuoco"
                bot.moves.append(bot.action)
                self.bullets.append([bot.x, bot.y, dx / length * speed, dy / length * speed, i, damage])

    @staticmethod
    def damage(bot, amount):
        previous = bot.hp
        bot.hp = max(0, bot.hp - (max(1, amount // 3) if bot.shield else amount))
        return previous - bot.hp

    def close_hit(self, attacker, target, amount, kind):
        bot, enemy = self.bots[attacker], self.bots[target]
        actual = self.damage(enemy, amount)
        bot.action = kind
        if kind not in bot.moves:
            bot.moves.append(kind)
        if actual:
            self.combat.append({"kind": kind, "bot": attacker, "target": target, "damage": actual})

    def resolve_melee(self):
        # Check both attacks against the same physical state; simultaneous
        # knockout is possible. Invalid/out-of-range attempts do not spend energy.
        ready = [bot.melee_pending and bot.hp > 0 and bot.energy >= MELEE_COST
                 and not bot.shield and arm_reaches(bot, self.bots[1 - i], self.map["blocks"])
                 for i, bot in enumerate(self.bots)]
        for i, bot in enumerate(self.bots):
            bot.melee_pending = False
            if ready[i]:
                bot.energy -= MELEE_COST
                bot.melee_cooldown = MELEE_COOLDOWN
                self.close_hit(i, 1 - i, MELEE_DAMAGE, "colpo")

    def resolve_contact(self, previous, blocks):
        a, b = self.bots
        dx, dy = b.x - a.x, b.y - a.y
        width = 2 * RADIUS
        if abs(dx) >= CONTACT_RELEASE or abs(dy) >= CONTACT_RELEASE:
            self.in_contact = False
        if abs(dx) > width or abs(dy) > width:
            return
        old_dx, old_dy = previous[1][0] - previous[0][0], previous[1][1] - previous[0][1]
        was_separate = abs(old_dx) >= width or abs(old_dy) >= width
        approaching = abs(dx) < abs(old_dx) or abs(dy) < abs(old_dy)
        if not self.in_contact:
            if (was_separate and approaching and a.hp > 0 and b.hp > 0
                    and not any(ray(a.x, a.y, b.x, b.y, block) for block in blocks)):
                # Both moving bodies participate in the impact; remaining
                # pressed together never becomes free continuous damage.
                self.close_hit(0, 1, CONTACT_DAMAGE, "urto")
                self.close_hit(1, 0, CONTACT_DAMAGE, "urto")
            self.in_contact = True
        if abs(dx) >= width or abs(dy) >= width:
            return

        # Resolve penetration along the entry axis (or the shortest axis in
        # an already overlapping state), not by swapping positions through
        # one another. Keep the existing arena geometry authoritative.
        axis = (0 if abs(old_dx) >= width else 1 if abs(old_dy) >= width
                else 0 if abs(dx) >= abs(dy) else 1)
        delta = (dx, dy)[axis]
        old_delta = (old_dx, old_dy)[axis]
        sign = 1 if (old_delta or delta) >= 0 else -1
        penetration = width - sign * delta
        pos = [(a.x, a.y), (b.x, b.y)]

        def free(point):
            x, y = point
            return (RADIUS <= x <= WIDTH - RADIUS and RADIUS <= y <= HEIGHT - RADIUS
                    and not any(intersects(x, y, block) for block in blocks))

        for share in (0.5, 0, 1):
            pa, pb = [list(point) for point in pos]
            pa[axis] -= sign * penetration * share
            pb[axis] += sign * penetration * (1 - share)
            if free(pa) and free(pb):
                a.x, a.y = pa
                b.x, b.y = pb
                if axis == 1:
                    upper, lower = (a, b) if sign > 0 else (b, a)
                    if upper.vy >= 0:
                        upper.grounded = True
                    upper.vy = 0
                    lower.vy = max(0, lower.vy)
                return
        # A narrow corner can block both displacement options. Undo the
        # conflicting motion; the previously valid positions are safe.
        a.x, a.y = previous[0]
        b.x, b.y = previous[1]
        if axis == 1:
            a.vy = b.vy = 0

    def step(self):
        blocks = self.map["blocks"]
        self.resolve_melee()
        previous = [(bot.x, bot.y) for bot in self.bots]
        for bot in self.bots:
            move_body(bot, blocks)
            bonus = 0.6 if self.charging(bot) else 0
            bot.energy = min(100, bot.energy + 0.18 + bonus)
            bot.cooldown = max(0, bot.cooldown - 1)
            bot.melee_cooldown = max(0, bot.melee_cooldown - 1)
            bot.shield = max(0, bot.shield - 1)
        self.resolve_contact(previous, blocks)
        remaining = []
        for x, y, dx, dy, owner, damage in self.bullets:
            nx, ny = x + dx, y + dy
            if not (0 <= nx <= WIDTH and 0 <= ny <= HEIGHT):
                continue
            if any(ray(x, y, nx, ny, block) for block in blocks):
                continue
            enemy = self.bots[1 - owner]
            if ray(x, y, nx, ny, [enemy.x - RADIUS, enemy.y - RADIUS, 24, 24]):
                self.damage(enemy, damage)
            else:
                remaining.append([nx, ny, dx, dy, owner, damage])
        self.bullets = remaining
        self.tick += 1
        a, b = [bot.hp for bot in self.bots]
        if min(a, b) == 0:
            self.winner = "A" if a > b else "B" if b > a else "pareggio"
            self.finish_reason = "doppio_ko" if a == b == 0 else "ko"
        elif self.tick >= self.end:
            self.timeout()

    def timeout(self):
        """A non-elimination at the time limit is always a draw."""
        if self.winner is None:
            self.winner = "pareggio"
            self.finish_reason = "tempo_scaduto"

    def frame(self, events=()):
        bots = []
        for bot in self.bots:
            bots.append({"x": round(bot.x, 2), "y": round(bot.y, 2),
                         "hp": bot.hp, "energy": round(bot.energy, 1), "shield": bot.shield,
                         "weapons": bot.weapons, "slot": bot.slot, "cooldown": bot.cooldown,
                         "melee_cooldown": bot.melee_cooldown, "action": bot.action,
                         "moves": list(bot.moves), "facing": bot.facing, "skin": bot.skin})
        combat, self.combat = self.combat, []
        return {"tick": self.tick, "time": 0 if self.finish_reason == "tempo_scaduto" else max(0, round((self.end - self.tick) / HZ, 1)),
                "bots": bots, "sensors": self.sensors,
                "bullets": [[round(x, 1), round(y, 1), owner] for x, y, _, _, owner, _ in self.bullets],
                "events": list(events), "combat": combat, "winner": self.winner, "finish_reason": self.finish_reason}
