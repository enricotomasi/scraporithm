"""Measure server pacing and worker resource use, excluding module compilation."""
import asyncio
from pathlib import Path
import resource
import time

from runner.process import Runner
from server.bots import SIMPLE
from server.matches import Coordinator, Match, Player


async def measure():
    runner = Runner()
    try:
        for debug in ([False, True] if hasattr(Player, "debug") else [False]):
            coordinator = Coordinator(runner)
            coordinator.duration = 6.7
            coordinator.countdown = 5
            players = tuple(Player(str(i), None, SIMPLE, ("standard",),
                                   **({"debug": debug} if debug else {})) for i in range(2))
            match = Match("benchmark", players, 42, "allenamento")
            usage = Path(f"/proc/{runner.process.pid}/stat")
            def ticks():
                return sum(map(int, usage.read_text().split()[13:15]))
            cpu = ticks()
            start = time.monotonic()
            await coordinator.play(match)
            elapsed = time.monotonic() - start
            frames = match.replay["frames"]
            assert frames[-1]["tick"] == 201 and not any(f["events"] for f in frames)
            import os
            print(f"debug={debug} total={elapsed:.2f}s active={elapsed-5:.2f}s "
                  f"worker CPU={(ticks()-cpu)/os.sysconf('SC_CLK_TCK'):.2f}s "
                  f"server peak={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.1f}MiB",
                  next(line for line in usage.with_name("status").read_text().splitlines()
                       if line.startswith("VmRSS")), flush=True)
    finally:
        runner.close()


if __name__ == "__main__":
    asyncio.run(measure())
