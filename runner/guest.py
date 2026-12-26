"""Runs inside CPython WASI. The host validates every returned field."""
import sys


class Console:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text[:max(0, 512 - len(self.text))]
        return len(text)

    def flush(self):
        pass


class Scan:
    def __init__(self, values):
        self.__dict__.update(values)


class Robot:
    def __init__(self, state, memory):
        for key in ("x", "y", "energia", "integrita", "scudo_attivo", "arma", "cooldown"):
            setattr(self, key, state[key])
        self.posizione = (self.x, self.y)
        self.memoria = memory
        self._scan = Scan(state["scan"])
        self._actions = {}

    def scan(self):
        return self._scan

    def muovi(self, direzione):
        self._actions["move"] = direzione

    def salta(self):
        self._actions["jump"] = True

    def mira(self, bersaglio, y=None):
        self._actions["aim"] = [bersaglio.x, bersaglio.y] if y is None else [bersaglio, y]

    def spara(self):
        self._actions["fire"] = True

    def scudo(self):
        self._actions["shield"] = True

    def seleziona_arma(self, slot):
        self._actions["slot"] = slot


def main():
    request = eval(sys.stdin.read(), {"__builtins__": {}})
    robot = Robot(request["state"], request["memory"])
    console = Console()
    stdout, stderr = sys.stdout, sys.stderr
    try:
        namespace = {"__name__": "bot"}
        sys.stdout = sys.stderr = console
        exec(compile(request["code"], "bot.py", "exec"), namespace)
        namespace["turno"](robot)
        if not isinstance(robot.memoria, dict):
            raise ValueError("robot.memoria deve essere un dizionario")
        packed = repr(robot.memoria)
        if len(packed) > 1024:
            raise ValueError("robot.memoria supera 1024 byte JSON")
        response = {"actions": robot._actions, "memory": robot.memoria}
    except Exception as error:
        response = {"error": f"{type(error).__name__}: {error}"[:300]}
    finally:
        sys.stdout, sys.stderr = stdout, stderr
    response["log"] = console.text
    print(repr(response))


if __name__ == "__main__":
    main()
