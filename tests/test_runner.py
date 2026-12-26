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
