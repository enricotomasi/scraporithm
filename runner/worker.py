"""Only the worker may instantiate Wasmtime. Bot source executes inside WASI."""
import json
import signal
import sys

from engine.game import Game
from runner.sandbox import Sandbox


def main():
    # Bound WASI output files independently of guest behavior.
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    sandbox = Sandbox()
    probe = sandbox.decide("def turno(robot): robot.salta()",
                           Game(0, [("standard",)] * 2).observe(0), {})
    if probe.get("actions") != {"jump": True}:
        print(probe, file=sys.stderr)
    print(json.dumps({"ready": probe.get("actions") == {"jump": True}}), flush=True)
    for line in sys.stdin.buffer:
        result = sandbox.decide(**json.loads(line))
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
