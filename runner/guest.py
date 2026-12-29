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
        for key in ("x", "y", "energia", "integrita", "scudo_attivo", "arma", "cooldown", "melee_cooldown",
                    "a_terra", "direzione", "casuale", "in_ricarica"):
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

    def colpisci(self):
        self._actions["melee"] = True

    def scudo(self):
        self._actions["shield"] = True

    def seleziona_arma(self, slot):
        self._actions["slot"] = slot


def primitive(value, depth=0):
    """Allow only exact built-in data before formatting a guest response."""
    kind = type(value)
    if depth > 16:
        raise ValueError("Struttura troppo profonda")
    if value is None or kind is str or kind is int or kind is float or kind is bool:
        return value
    if kind is list or kind is tuple:
        return [primitive(item, depth + 1) for item in value]
    if kind is dict:
        if any(type(key) is not str for key in value):
            raise ValueError("Le chiavi devono essere stringhe")
        return {key: primitive(item, depth + 1) for key, item in value.items()}
    raise ValueError("Valore non supportato")


def diagnostic(error):
    # Built-in syntax diagnostics include the source position. Other exception
    # arguments can hold arbitrary objects, including custom __str__/__repr__.
    if type(error) is SyntaxError or type(error) is IndentationError:
        return f"Riga {error.lineno}: {error.msg}"[:300]
    args = BaseException.args.__get__(error)
    message = args[0] if args and type(args[0]) is str else "Errore nel programma"
    return (type(error).__name__ + ": " + message)[:300]


def main():
    request = eval(sys.stdin.read(), {"__builtins__": {}})
    robot = Robot(request["state"], request["memory"])
    console = Console()
    stdout, stderr = sys.stdout, sys.stderr
    recorder = Recorder() if request["debug"] else None
    try:
        namespace = {"__name__": "bot"}
        sys.stdout = sys.stderr = console
        program = compile(request["code"], "bot.py", "exec")
        if recorder:
            sys.settrace(recorder.trace)
        exec(program, namespace)
        namespace["turno"](robot)
        if not isinstance(robot.memoria, dict):
            raise ValueError("robot.memoria deve essere un dizionario")
        memory = primitive(robot.memoria)
        packed = repr(memory)
        if len(packed) > 1024:
            raise ValueError("robot.memoria supera 1024 byte JSON")
        response = {"actions": primitive(robot._actions), "memory": memory}
    except Exception as error:
        response = {"error": diagnostic(error)}
    finally:
        sys.settrace(None)
        sys.stdout, sys.stderr = stdout, stderr
    if recorder:
        response["trace"] = {"lines": recorder.lines, "locals": recorder.locals,
                             "limited": recorder.remaining == 0}
    response["log"] = console.text
    print(repr(primitive(response)))


if __name__ == "__main__":
    main()
