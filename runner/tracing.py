"""Included only in the WASI guest when tracing is enabled."""
class Recorder:
    def __init__(self):
        self.lines = []
        self.remaining = 256
        self.locals = {}

    def trace(self, frame, event, arg):
        if frame.f_code.co_filename != "bot.py":
            return None
        if self.remaining == 0:
            sys.settrace(None)
            return None
        self.remaining -= 1
        if event == "line":
            self.lines.append((frame.f_lineno, frame.f_code.co_name[:40]))
            if len(self.lines) > 8:
                self.lines.pop(0)
        elif event in ("return", "exception") and frame.f_code.co_name != "<module>":
            # Never stringify a local. Only copy exact scalar types from bot frames.
            values = {}
            for index, (key, value) in enumerate(frame.f_locals.items()):
                if index >= 24 or len(values) >= 6:
                    break
                if type(key) is not str or len(key) > 32 or key.startswith("_"):
                    continue
                kind = type(value)
                if kind is str:
                    values[key] = value[:48]
                elif value is None or kind is bool:
                    values[key] = value
                elif kind is int and abs(value) < 2**53:
                    values[key] = value
                elif kind is float and -1e100 < value < 1e100:
                    values[key] = value
            if values:
                self.locals[frame.f_code.co_name[:40]] = values
                if len(self.locals) > 2:
                    del self.locals[next(iter(self.locals))]
        return self.trace
