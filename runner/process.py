"""Supervise the dedicated Wasmtime process from the application."""
import json
import os
import selectors
import subprocess
import sys
import tempfile
import threading

from runner.sandbox import ROOT


class Runner:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.directory = None
        self.closed = False
        self._start()

    def _start(self):
        env = {name: os.environ[name] for name in ("SCRAP_RUNTIME", "SCRAP_TMP", "RAYON_NUM_THREADS")
               if name in os.environ}
        env.setdefault("RAYON_NUM_THREADS", "2")
        parent = env.get("SCRAP_TMP", ROOT / ".runtime")
        self.directory = tempfile.TemporaryDirectory(prefix="runner-", dir=parent)
        env["SCRAP_TMP"] = self.directory.name
        try:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "runner.worker"], cwd=ROOT, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            )
            if self._read(60) != {"ready": True}:
                raise RuntimeError("Runner WASI non disponibile")
        except (OSError, RuntimeError):
            self._stop()
            raise

    def _read(self, timeout):
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            if not selector.select(timeout):
                raise RuntimeError("Timeout runner")
            line = self.process.stdout.readline(8193)
        if not line or len(line) > 8192:
            raise RuntimeError("Risposta runner non valida")
        try:
            return json.loads(line)
        except ValueError as error:
            raise RuntimeError("Risposta runner non valida") from error

    def decide(self, code, state, memory, debug=False):
        with self.lock:
            if self.closed:
                return {"error": "Runner arrestato"}
            try:
                if self.process is None:
                    self._start()
                data = json.dumps({"code": code, "state": state, "memory": memory, "debug": debug}).encode()
                self.process.stdin.write(data + b"\n")
                self.process.stdin.flush()
                return self._read(2)
            except (OSError, RuntimeError):
                self._stop()
                return {"error": "Runner interrotto; turno saltato"}

    def _stop(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None

    def close(self):
        with self.lock:
            self.closed = True
            self._stop()
