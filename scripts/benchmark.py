"""Measure end-to-end decisions with the production worker."""
from statistics import median, quantiles
from time import perf_counter

from engine.game import Game
from runner.process import Runner
from server.bots import SIMPLE


def main():
    runner = Runner()
    game = Game(42, [("standard",)] * 2)
    samples = []
    try:
        for i in range(40):
            start = perf_counter()
            result = runner.decide(SIMPLE, game.sensors[i % 2], {})
            if "error" in result:
                raise RuntimeError(result["error"])
            samples.append((perf_counter() - start) * 1000)
    finally:
        runner.close()
    print(f"{len(samples)} WASI decisions: median {median(samples):.1f} ms, "
          f"p95 {quantiles(samples, n=20)[18]:.1f} ms")


if __name__ == "__main__":
    main()
