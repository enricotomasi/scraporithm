"""Validate the untrusted guest response before it reaches the coordinator."""
import json
import math


def string(value, limit):
    if type(value) is not str or len(value) > limit:
        raise ValueError
    value.encode("utf-8")
    return value


def scalar(value):
    if value is None or type(value) is bool:
        return value
    if type(value) is int and abs(value) < 2**53:
        return value
    if type(value) is float and math.isfinite(value) and abs(value) < 1e100:
        return value
    return string(value, 48)


def trace_data(data, line_count):
    if type(data) is not dict:
        raise ValueError
    lines, scopes = data.get("lines"), data.get("locals")
    if type(lines) is not list or len(lines) > 8 or type(scopes) is not dict or len(scopes) > 2:
        raise ValueError
    checked = []
    for item in lines:
        if type(item) not in (tuple, list) or len(item) != 2:
            raise ValueError
        line, function = item
        if type(line) is not int or not 1 <= line <= line_count:
            raise ValueError
        checked.append([line, string(function, 40)])
    local_values = {}
    for function, values in scopes.items():
        if type(values) is not dict or len(values) > 6:
            raise ValueError
        local_values[string(function, 40)] = {
            string(name, 32): scalar(value) for name, value in values.items()
        }
    if type(data.get("limited")) is not bool:
        raise ValueError
    return {"lines": checked, "locals": local_values, "limited": data["limited"]}


def commands(actions):
    if type(actions) is not dict:
        raise ValueError
    for name, value in actions.items():
        if name in ("fire", "jump", "shield", "melee") and type(value) is bool:
            continue
        if name == "move" and value in ("destra", "sinistra", "fermo"):
            continue
        if name == "slot" and type(value) is int and value in (0, 1):
            continue
        if name == "aim" and type(value) is list and len(value) == 2 and all(
            type(n) in (float, int) and -2000 <= n <= 2000 for n in value
        ):
            continue
        raise ValueError
    return actions


def validate(result, code, debug):
    if type(result) is not dict:
        raise ValueError
    safe = {"log": string(result.get("log", ""), 512)}
    if "error" in result:
        safe["error"] = string(result["error"], 300)
    else:
        memory = result.get("memory")
        packed = json.dumps(memory, allow_nan=False)
        if type(memory) is not dict or len(packed) > 1024:
            raise ValueError
        safe.update(actions=commands(result.get("actions")), memory=json.loads(packed))
    if debug and "trace" in result:
        safe["trace"] = trace_data(result["trace"], len(code.splitlines()))
    if len(json.dumps(safe, allow_nan=False)) > 8190:
        raise ValueError
    return safe
