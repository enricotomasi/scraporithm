import ast
import json
import os
import resource
from pathlib import Path
import tempfile
import threading
import time

import wasmtime

ROOT = Path(__file__).resolve().parents[1]
MAX_CODE = 12_000


class Sandbox:
    def __init__(self, runtime=None):
        self.runtime = Path(runtime or os.getenv("SCRAP_RUNTIME", ROOT / ".runtime/cpython-3.15.3"))
        config = wasmtime.Config()
        config.consume_fuel = True
        config.epoch_interruption = True
        self.engine = wasmtime.Engine(config)
        self.module = wasmtime.Module.from_file(self.engine, self.runtime / "python.wasm")
        self.guest = (ROOT / "runner/guest.py").read_text()
        threading.Thread(target=self._clock, daemon=True).start()

    def _clock(self):
        while True:
            time.sleep(0.01)
            self.engine.increment_epoch()

    def decide(self, code, state, memory):
        if len(code.encode()) > MAX_CODE:
            return {"error": "Script troppo grande"}
        config = wasmtime.WasiConfig()
        config.argv = ["python", "-P", "-s", "-S", "-B", "-c",
                       "import sys; sys.path[:]=['/lib'];\n" + self.guest]
        config.env = [("PYTHONPATH", "/lib"), ("PYTHONHASHSEED", "0")]
        config.preopen_dir(str(self.runtime / "lib"), "/lib",
                           wasmtime.DirPerms.READ_ONLY, wasmtime.FilePerms.READ_ONLY)
        with tempfile.TemporaryDirectory(dir=os.getenv("SCRAP_TMP", ROOT / ".runtime")) as directory:
            input_path = Path(directory) / "input.json"
            input_path.write_text(repr({"code": code, "state": state, "memory": memory}))
            config.stdin_file = str(input_path)
            output_path = Path(directory) / "output"
            config.stdout_file = str(output_path)
            config.stderr_file = os.devnull
            store = wasmtime.Store(self.engine)
            store.set_limits(memory_size=64 * 1024 * 1024, instances=1, memories=1)
            store.set_fuel(1_800_000_000)
            store.set_epoch_deadline(50)
            store.set_wasi(config)
            try:
                linker = wasmtime.Linker(self.engine)
                linker.define_wasi()
                instance = linker.instantiate(store, self.module)
                file_limit = resource.getrlimit(resource.RLIMIT_FSIZE)
                resource.setrlimit(resource.RLIMIT_FSIZE, (8192, file_limit[1]))
                try:
                    instance.exports(store)["_start"](store)
                finally:
                    resource.setrlimit(resource.RLIMIT_FSIZE, file_limit)
                with output_path.open("rb") as stream:
                    output = stream.read(8193)
                if len(output) > 8192:
                    raise ValueError
                result = ast.literal_eval(output.decode())
                if not isinstance(result, dict):
                    raise ValueError
                if "error" in result:
                    return {"error": str(result["error"])[:300], "log": self._log(result)}
                actions = result.get("actions")
                memory = result.get("memory")
                if not isinstance(actions, dict) or not isinstance(memory, dict):
                    raise ValueError
                if len(json.dumps(memory, allow_nan=False)) > 1024:
                    raise ValueError
                return {"actions": json.loads(json.dumps(actions, allow_nan=False)),
                        "memory": json.loads(json.dumps(memory, allow_nan=False)), "log": self._log(result)}
            except wasmtime.Trap:
                return {"error": "Limite WASI raggiunto o esecuzione interrotta"}
            except (wasmtime.WasmtimeError, ValueError, SyntaxError, UnicodeError, TypeError, RecursionError):
                return {"error": "Esecuzione WASI fallita o risposta non valida"}

    @staticmethod
    def _log(result):
        return str(result.get("log", ""))[:512]
