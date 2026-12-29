import pytest

from engine.game import FLOOR, Game, WIDTH, arena, intersects

LOADOUT = [("standard",)] * 2


def test_arena_reproducibility_and_ground_route():
    assert len({str(arena(seed)) for seed in range(50)}) == 50
    for seed in range(50):
        layout = arena(seed)
        assert layout == arena(seed)
        for x, y, w, h in layout["blocks"]:
            assert [WIDTH - x - w, y, w, h] in layout["blocks"]
        for x, y in layout["spawns"]:
            assert not any(intersects(x, y, block) for block in layout["blocks"])
        game = Game(seed, LOADOUT)
        for _ in range(255):
            if game.tick % 3 == 0:
                game.apply(0, {"move": "destra", "jump": True})
            game.step()
        assert game.bots[0].x > 750


def test_cover_jump_and_collision():
    game = Game(1, LOADOUT)
    a, b = game.bots
    game.map["blocks"] = [[0, FLOOR, 960, 34], [180, 368, 20, 38]]
    a.x, b.x = 150, 220
    assert not game.observe(0)["scan"]["visibile"]
    assert "x" not in game.observe(0)["scan"]
    game.apply(0, {"move": "destra", "fire": True})
    for _ in range(10):
        game.step()
    assert a.x <= 168 and b.hp == 100
    b.x = 300  # Isolate the cover traversal; robot contacts are tested separately.
    game.apply(0, {"jump": True})
    for _ in range(35):
        game.step()
    assert a.x > 212 and a.grounded


def test_shield_damage_energy_cooldown_and_selection():
    game = Game(3, [("standard", "pesante"), ("standard",)])
    a, b = game.bots
    a.x, b.x = 90, 130
    game.apply(1, {"shield": True})
    game.apply(0, {"fire": True, "slot": 1})
    assert a.cooldown == 54 and a.energy == 77
    game.apply(0, {"fire": True, "slot": 0})
    assert len(game.bullets) == 1
    for _ in range(5):
        game.step()
    assert b.hp == 92
    assert b.shield > 0
    assert a.cooldown == 49
    game.apply(0, {"slot": 88})
    assert a.slot == 0
    with pytest.raises(ValueError):
        Game(1, [("standard", "rapida", "pesante"), ("standard",)])


def test_determinism_and_end_rules():
    def simulate():
        game = Game(9, LOADOUT, 1)
        frames = []
        while not game.winner:
            for i, move in enumerate(("destra", "sinistra")):
                game.apply(i, {"move": move, "jump": True, "fire": True})
            game.step()
            frames.append(game.frame())
        return frames
    assert simulate() == simulate()
    assert simulate()[-1]["winner"] == "pareggio"
    game = Game(9, LOADOUT, 1)
    game.bots[0].hp = 0
    game.step()
    assert game.winner == "B"


def test_time_limit_is_draw_even_with_different_integrity():
    game = Game(9, LOADOUT, 1)
    game.bots[0].hp = 10
    for _ in range(29):
        game.step()
    assert game.winner is None
    game.step()
    assert game.frame()["time"] == 0
    assert game.winner == "pareggio" and game.finish_reason == "tempo_scaduto"


def test_ko_at_final_tick_and_double_ko_are_distinct_from_timeout():
    for hp, winner, reason in (
        ([0, 100], "B", "ko"), ([0, 0], "pareggio", "doppio_ko")
    ):
        game = Game(9, LOADOUT, 1)
        for _ in range(29):
            game.step()
        for bot, value in zip(game.bots, hp):
            bot.hp = value
        game.step()
        assert (game.winner, game.finish_reason) == (winner, reason)
        game.timeout()
        assert (game.winner, game.finish_reason) == (winner, reason)


def test_thousand_arenas_two_physical_crossings():
    from engine.game import THEMES, traversable
    themes, sizes = set(), set()
    for seed in range(1000):
        candidate = arena(seed)
        themes.add(candidate["theme"])
        sizes.add(len(candidate["blocks"]))
        assert all([WIDTH - x - w, y, w, h] in candidate["blocks"]
                   for x, y, w, h in candidate["blocks"])
        assert traversable(candidate)
    assert themes == set(THEMES) and len(sizes) == 4
    blocked = arena(1)
    blocked["blocks"].append([460, 0, 40, FLOOR])
    assert not traversable(blocked)


def test_depot_seed_background_is_not_a_solid_but_crates_are():
    game = Game(1291577648, LOADOUT)
    a, b = game.bots
    assert game.map["theme"] == "deposito"
    a.x, b.x = 444, 556
    assert game.observe(0)["scan"]["visibile"]
    game.apply(0, {"fire": True})
    for _ in range(10):
        game.step()
    assert b.hp == 88  # The background locker is not in the collision map.

    game = Game(1291577648, LOADOUT)
    a, b = game.bots
    a.x, b.x = 290, 370  # A real marked crate occupies x=320..340.
    assert not game.observe(0)["scan"]["visibile"]
    game.apply(0, {"fire": True})
    for _ in range(10):
        game.step()
    assert b.hp == 100
    assert not game.bullets


def clear_duel(distance=30):
    g = Game(1, LOADOUT)
    g.map["blocks"] = [[0, FLOOR, WIDTH, 34]]
    g.map["chargers"] = []
    a, b = g.bots
    a.x, b.x = 300, 300 + distance
    a.move = b.move = 0
    return g


def test_gun_intervals_and_lightest_gun_stronger_than_arm():
    from engine.game import WEAPONS, MELEE_DAMAGE
    assert {weapon: stats[2] for weapon, stats in WEAPONS.items()} == {
        "standard": 30, "rapida": 18, "pesante": 54
    }
    assert all(stats[0] > MELEE_DAMAGE for stats in WEAPONS.values())
    game = clear_duel(120)
    game.apply(0, {"fire": True})
    assert game.bots[0].cooldown == 30
    for _ in range(29):
        game.step()
    game.apply(0, {"fire": True})
    assert game.bots[0].cooldown == 1
    game.step()
    game.apply(0, {"fire": True})
    assert game.bots[0].cooldown == 30


@pytest.mark.parametrize("attacker", [0, 1])
def test_arm_is_mirrored_close_facing_costed_and_cooldown(attacker):
    from engine.game import MELEE_COST, MELEE_COOLDOWN, MELEE_DAMAGE
    game = clear_duel()
    a, b = game.bots[attacker], game.bots[1 - attacker]
    assert game.observe(attacker)["scan"]["a_portata"]
    game.apply(attacker, {"melee": True, "fire": True})
    game.step()
    assert a.energy == pytest.approx(100 - MELEE_COST + .18)
    assert a.melee_cooldown == MELEE_COOLDOWN - 1
    assert b.hp == 100 - MELEE_DAMAGE and not game.bullets
    frame = game.frame()
    assert frame["combat"] == [{"kind": "colpo", "bot": attacker, "target": 1-attacker, "damage": MELEE_DAMAGE}]
    assert frame["bots"][attacker]["action"] == "colpo" and game.frame()["combat"] == []
    game.apply(attacker, {"melee": True})
    game.step()
    assert b.hp == 100 - MELEE_DAMAGE
    for _ in range(MELEE_COOLDOWN - 2):
        game.step()
    assert game.bots[attacker].melee_cooldown == 0
    game.apply(attacker, {"melee": True})
    game.step()
    assert b.hp == 100 - 2 * MELEE_DAMAGE


@pytest.mark.parametrize("case", ["far", "behind", "wall", "above", "low_energy", "shield", "dead"])
def test_arm_only_hits_legal_targets(case):
    game = clear_duel()
    a, b = game.bots
    if case == "far":
        b.x += 8
    elif case == "behind":
        a.facing = -1
    elif case == "wall":
        game.map["blocks"].append([314, FLOOR-24, 2, 24])
    elif case == "above":
        b.y -= 16
    elif case == "low_energy":
        a.energy = 2
    elif case == "shield":
        a.shield = 4
    elif case == "dead":
        a.hp = 0
    game.apply(0, {"melee": True})
    game.step()
    assert b.hp == 100
    assert a.melee_cooldown == 0
    assert not game.frame()["combat"]


def test_arm_simultaneous_shield_and_double_ko():
    game = clear_duel()
    game.apply(0, {"melee": True})
    game.apply(1, {"shield": True})
    game.step()
    assert game.bots[1].hp == 99  # Shield was applied before either arm hit.
    game = clear_duel()
    for i, bot in enumerate(game.bots):
        bot.hp = 4
        game.apply(i, {"melee": True})
    game.step()
    assert game.winner == "pareggio" and game.finish_reason == "doppio_ko"


def test_impact_is_physical_mirrored_and_not_continuous():
    from engine.game import RADIUS
    game = clear_duel(32)
    a, b = game.bots
    game.apply(0, {"move": "destra"})
    game.apply(1, {"move": "sinistra"})
    game.step()
    frame = game.frame()
    assert [a.hp,b.hp] == [98,98]
    assert {entry["kind"] for entry in frame["combat"]} == {"urto"}
    assert len(frame["combat"]) == 2
    for _ in range(20):
        game.step()
    assert b.x - a.x >= 2 * RADIUS - 1e-8
    assert [a.hp,b.hp] == [98,98]
    assert game.frame()["combat"] == []
    game.apply(0, {"move": "sinistra"})
    game.apply(1, {"move": "destra"})
    for _ in range(3):
        game.step()
    game.apply(0, {"move": "destra"})
    game.apply(1, {"move": "sinistra"})
    for _ in range(3):
        game.step()
    assert [a.hp,b.hp] == [96,96]


def test_static_contact_does_not_inflict_damage_and_jump_clears_opponent():
    game = clear_duel(24)
    a, b = game.bots
    for _ in range(10):
        game.step()
    assert [a.hp,b.hp] == [100,100] and not game.frame()["combat"]
    game.apply(0, {"move": "destra", "jump": True})
    for _ in range(30):
        game.step()
    assert a.x > b.x and [a.hp,b.hp] == [100,100]
