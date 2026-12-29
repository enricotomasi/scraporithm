"""Regression cases for training use the same CPython WASI worker as live matches."""
import pytest

from engine.game import Game
from runner.process import Runner
from server.bots import BOTS, SIMPLE

PREVIOUS = """def turno(robot):
    nemico = robot.scan()
    if nemico.visibile:
        robot.muovi("fermo")
        robot.mira(nemico)
        robot.spara()
    else:
        robot.muovi("destra" if robot.x < 480 else "sinistra")
        robot.salta()
"""
STANDARD = [("standard",)] * 2


@pytest.fixture(scope="module")
def worker():
    runner = Runner()
    yield runner
    runner.close()


def decide(worker, program, state, memory=None):
    decision = worker.decide(program, state, memory or {})
    assert "error" not in decision, decision
    return decision


@pytest.mark.parametrize("program", [PREVIOUS, SIMPLE], ids=["v02", "attuale"])
def test_depot_stall(worker, program):
    game = Game(8, STANDARD)
    assert game.map["theme"] == "deposito"
    positions = [[], []]
    jumps = [0, 0]
    energy = [100, 100]
    while game.tick <= 245 and not game.winner:
        inputs = [game.observe(i) for i in range(2)]
        for i, bot in enumerate(game.bots):
            result = decide(worker, program, inputs[i], bot.memory)
            bot.memory = result["memory"]
            game.apply(i, result["actions"])
            if game.tick >= 100:
                positions[i].append(bot.x)
                jumps[i] += "salto" in bot.moves
            energy[i] = min(energy[i], bot.energy)
        for _ in range(5):
            game.step()
            if game.winner:
                break
    if program == PREVIOUS:
        assert [set(xs) for xs in positions] == [{320}, {640}]
        assert jumps == [5, 5]
        # Slower projectile cooldowns reduce the legacy script's energy drain,
        # but its actual regression (stalled positions and repeated jumps) remains.
        assert max(energy) < 60
    else:
        assert max(positions[0]) > 380 and min(positions[1]) < 580
        assert max(jumps) < 3
        assert min(energy) >= 9


def test_example_conserves_energy_and_changes_direction(worker):
    game = Game(8, STANDARD)
    state = game.observe(0)
    state["energia"] = 19
    state["scan"]["distanza_ostacolo"] = 16
    result = decide(worker, SIMPLE, state, {"x": state["x"], "verso": 1})
    assert result["actions"] == {"move": "sinistra"}
    state["scan"].update(visibile=True, x=255, y=394)
    retreat = decide(worker, SIMPLE, state)
    assert retreat["actions"] == {"move": "sinistra"}
    assert retreat["memory"]["fuga"] == -1
    state["scan"]["visibile"] = False
    state["energia"] = 30
    assert decide(worker, SIMPLE, state, retreat["memory"])["actions"]["move"] == "sinistra"
    state["energia"] = 50
    state["scan"]["visibile"] = True
    assert decide(worker, SIMPLE, state, retreat["memory"])["actions"]["fire"]


def test_perception_is_symmetric_repeatable_and_occluded():
    game = Game(5, STANDARD)
    left, right = [game.observe(i) for i in range(2)]
    assert left["a_terra"] and left["direzione"] == -right["direzione"] == 1
    assert left["casuale"] == right["casuale"] == Game(5, STANDARD).observe(0)["casuale"]
    assert Game(6, STANDARD).observe(0)["casuale"] != left["casuale"]
    assert game.map["chargers"][0] in left["scan"]["ricariche"]
    game.bots[0].x = 160
    game.bots[1].x = 240
    game.map["chargers"] = [[110, 394], [235, 394], [660, 394]]
    game.map["blocks"].append([196, 354, 16, 52])
    scan = game.observe(0)["scan"]
    assert not scan["visibile"] and "x" not in scan and "y" not in scan
    assert scan["ricariche"] == [] and scan["distanza_ostacolo"] == 40
    game.bots[0].x = 110
    assert game.observe(0)["in_ricarica"]


@pytest.mark.parametrize("level", BOTS)
def test_adaptive_is_reproducible_in_wasi(worker, level):
    program = BOTS[level]
    game = Game(8, STANDARD)
    state = game.observe(1)
    first = decide(worker, program, state)
    assert first == decide(worker, program, state)
    assert first["memory"] != decide(worker, program, Game(10, STANDARD).observe(1))["memory"]
    assert len(program.encode()) <= 12000


def test_hard_remembers_seen_target_and_seeks_observed_charger(worker):
    game = Game(8, STANDARD)
    code = BOTS["difficile"]
    initial = decide(worker, code, game.observe(1))
    assert "nemico" not in initial["memory"]
    game.bots[0].x = 720
    seen = decide(worker, code, game.observe(1), initial["memory"])
    assert seen["memory"]["nemico"] == 720
    game.bots[0].x = 80
    game.bots[1].x = 725
    game.bots[1].energy = 14
    state = game.observe(1)
    assert not state["scan"]["visibile"]
    retreat = decide(worker, code, state, seen["memory"])
    assert retreat["memory"]["nemico"] == 720
    assert retreat["actions"]["move"] == "destra"


@pytest.mark.parametrize("level", BOTS)
def test_reported_depot_seed_repositions_in_wasi(worker, level):
    # The reported match stopped on the ground around x=444/556. In the
    # original script both robots deliberately stopped as soon as visible
    # and easy training ended with both at zero HP. The arena is traversable.
    game = Game(1291577648, STANDARD, 30)
    assert game.map["theme"] == "deposito"
    positions = [set(), set()]
    while not game.winner and game.tick <= 220:
        inputs = [game.observe(i) for i in range(2)]
        for i, program in enumerate((SIMPLE, BOTS[level])):
            bot = game.bots[i]
            result = decide(worker, program, inputs[i], bot.memory)
            bot.memory = result["memory"]
            game.apply(i, result["actions"])
            if game.tick >= 100:
                positions[i].add(bot.x)
        for _ in range(5):
            game.step()
            if game.winner:
                break
    assert all(len(pos) >= 2 for pos in positions), positions
    assert all(max(pos) - min(pos) >= 20 for pos in positions), positions


def test_example_prefers_clearable_obstacle_before_reversing(worker):
    game = Game(1291577648, STANDARD)
    state = game.observe(0)
    state["scan"]["distanza_ostacolo"] = 16
    state["energia"] = 100
    result = decide(worker, SIMPLE, state, {"x": state["x"], "verso": 1})
    assert result["actions"] == {"move": "destra", "jump": True}
    result = decide(worker, SIMPLE, state, {"x": state["x"], "verso": 1, "tentativi": 2})
    assert result["actions"] == {"move": "sinistra"}


@pytest.mark.parametrize("program", [SIMPLE, *BOTS.values()])
@pytest.mark.parametrize("side", [0, 1])
def test_builtin_bots_arm_and_low_energy_retreat(worker, program, side):
    game = Game(1, STANDARD)
    game.map["blocks"] = [[0, 406, 960, 34]]
    game.map["chargers"] = []
    game.bots[0].x, game.bots[1].x = 300, 330
    state = game.observe(side)
    assert state["scan"]["a_portata"]
    result = decide(worker, program, state)
    assert result["actions"].get("melee") is True
    state["energia"] = 20
    result = decide(worker, program, state)
    assert result["actions"]["move"] == ("sinistra" if side == 0 else "destra")
    assert not result["actions"].get("melee") and not result["actions"].get("fire")
