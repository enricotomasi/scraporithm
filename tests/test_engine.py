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
    assert a.cooldown == 33 and a.energy == 77
    game.apply(0, {"fire": True, "slot": 0})
    assert len(game.bullets) == 1
    for _ in range(5):
        game.step()
    assert b.hp == 92
    assert b.shield > 0
    assert a.cooldown == 28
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
