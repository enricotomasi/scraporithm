import pytest

from engine.game import Game
from runner.process import Runner


@pytest.fixture(scope="module")
def runner():
    process = Runner()
    yield process
    process.close()


def run(runner, code, memory=None):
    state = Game(2, [("standard",)] * 2).observe(0)
    return runner.decide(code, state, memory or {})


def test_real_python_and_memory(runner):
    code = """def turno(robot):
    robot.memoria["n"] = robot.memoria.get("n", 0) + 1
    if robot.memoria["n"] == 2:
        robot.muovi("sinistra")
    print(robot.memoria["n"])
"""
    a = run(runner, code)
    b = run(runner, code, a["memory"])
    assert a["actions"] == {} and b["actions"] == {"move": "sinistra"}
    assert b["log"].strip() == "2"


@pytest.mark.parametrize("code", [
    "def turno(robot):\n while True: pass",
    "def turno(robot):\n robot.memoria['x'] = 'a' * 2000",
    "def turno(robot):\n x = bytearray(256 * 1024 * 1024)",
    "def turno(robot):\n raise ValueError('problema')",
    "def turno(:",
    "def turno(robot):\n open('/etc/passwd').read()",
    "def turno(robot):\n open('/lib/encodings/__init__.py', 'w')",
    "def turno(robot):\n import socket; socket.socket().connect(('127.0.0.1',8765))",
])
def test_fail_closed_and_recover(runner, code):
    assert "error" in run(runner, code)
    assert run(runner, "def turno(robot): robot.salta()")["actions"] == {"jump": True}


def test_environment_and_output_limit(runner):
    code = """def turno(robot):
    import os
    print(os.environ.get("HOME", "isolato"))
    print("x" * 8000)
"""
    result = run(runner, code)
    assert result["log"].startswith("isolato\n")
    assert len(result["log"]) == 512


def test_trace_records_helper_and_exact_scalars_only(runner):
    code = """class Private:
    def __repr__(self):
        raise AssertionError("repr called")
def helper(n):
    answer = n + 4
    return answer
def turno(robot):
    obj = Private()
    secret = helper(38)
    robot.salta()
"""
    state = Game(3, [("standard",)] * 2).observe(0)
    actual = runner.decide(code, state, {}, True)
    trace = actual["trace"]
    assert trace["lines"][-1] == [10, "turno"]
    assert [6, "helper"] in trace["lines"]
    assert trace["locals"] == {"helper": {"n": 38, "answer": 42}, "turno": {"secret": 42}}
    assert "trace" not in runner.decide(code, state, {})
    assert actual["actions"] == {"jump": True}
    failure = runner.decide("def turno(robot):\n v = 7\n raise ValueError('errore')", state, {}, True)
    assert "errore" in failure["error"] and failure["trace"]["lines"][-1][0] == 3
    assert failure["trace"]["locals"]["turno"]["v"] == 7
    limited = runner.decide("def turno(robot):\n for i in range(500):\n  robot.salta()", state, {}, True)
    assert limited["trace"]["limited"]
    assert len(limited["trace"]["lines"]) <= 8
    assert limited["actions"] == {"jump": True}
    assert "error" in runner.decide("def turno(robot):\n while True: pass", state, {}, True)


def test_invalid_debug_protocol():
    from runner.protocol import validate
    for extra in ({"lines": [[99, "turno"]]}, {"lines": [[1, "x"]] * 9},
                  {"locals": {"turno": {"bad": []}}}, {"locals": {"x": {"n": float("inf")}}},
                  {"locals": {"x": {"n": "y" * 49}}}, {"limited": 1}):
        trace = {"lines": [], "locals": {}, "limited": False, **extra}
        with pytest.raises(ValueError):
            validate({"trace": trace, "actions": {}, "memory": {}}, "pass", True)
    with pytest.raises(ValueError):
        validate({"actions": {"fire": "yes"}, "memory": {}}, "pass", False)


def test_melee_command_and_cooldown_through_wasi(runner):
    actual = run(runner, "def turno(robot):\n    if robot.melee_cooldown == 0: robot.colpisci()")
    assert actual["actions"] == {"melee": True}
    from runner.protocol import validate
    with pytest.raises(ValueError):
        validate({"actions": {"melee": "yes"}, "memory": {}}, "pass", False)
