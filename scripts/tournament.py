"""Run unpaced training games with the real physics and sandbox."""
import argparse
import json
from pathlib import Path

from engine.game import Game, HZ
from runner.process import Runner
from server.bots import BOTS, SIMPLE


def play(runner, seed, level, seconds=150, challenger=SIMPLE):
    game = Game(seed, [("standard",)] * 2, seconds)
    codes = [challenger, BOTS[level]]
    metrics = [dict(min_energy=100, idle=0, longest=0, jumps=0, shots=0, charging=0) for _ in codes]
    streak = [0, 0]
    while game.winner is None:
        if game.tick % 5 == 0:
            inputs = [game.observe(i) for i in range(2)]
            for i, bot in enumerate(game.bots):
                result = runner.decide(codes[i], inputs[i], bot.memory)
                if "error" in result:
                    raise RuntimeError((seed, level, game.tick, i, result["error"]))
                bot.memory = result["memory"]
                game.apply(i, result["actions"])
                metrics[i]["jumps"] += "salto" in bot.moves
                metrics[i]["shots"] += "fuoco" in bot.moves
                metrics[i]["min_energy"] = min(metrics[i]["min_energy"], round(bot.energy, 2))
        old = [bot.x for bot in game.bots]
        game.step()
        for i, bot in enumerate(game.bots):
            still = old[i] == bot.x
            streak[i] = streak[i] + 1 if still else 0
            metrics[i]["idle"] += still
            metrics[i]["longest"] = max(metrics[i]["longest"], streak[i])
            metrics[i]["charging"] += game.charging(bot)
    return dict(seed=seed, level=level, theme=game.map["theme"], winner=game.winner,
                seconds=round(game.tick / HZ, 2), hp=[bot.hp for bot in game.bots], metrics=metrics)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--level", choices=BOTS)
    parser.add_argument("--challenger", type=Path, help="File Python da provare come robot A in WASI")
    parser.add_argument("--seconds", type=int, default=150)
    parser.add_argument("--seeds", type=int, nargs="+", default=[8, 0, 2, 5, 1, 9, 6, 7, 3, 11, 10, 13, 4, 12, 14, 16])
    args = parser.parse_args()
    challenger = args.challenger.read_text() if args.challenger else SIMPLE
    runner = Runner()
    try:
        for seed in args.seeds:
            for level in ([args.level] if args.level else BOTS):
                print(json.dumps(play(runner, seed, level, args.seconds, challenger)), flush=True)
    finally:
        runner.close()


if __name__ == "__main__":
    main()
