"""Bind each SDK decision to the exact readback observed by the parent process."""
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread

from demo.prepare_openjiuwen import child_env
from runtime.runproof_runtime.effectwitness import timeout_jiuwen as sdk
from .policy import DEEPSEEK, FIXTURE, INDEXED, Inquiry
from .sources import canonical, need, strict

ROOT = Path(__file__).resolve().parents[3]


def scripted(view):
    """Offline feedback-sensitive smoke path. This never calls a provider."""
    seen = view["observations"]
    if "state" not in seen:
        return "state", None
    snap = seen["state"]["snapshot"]
    if not snap or snap["transaction"] == "unknown":
        return "hold", None
    if "receipts" not in seen:
        return "receipts", None
    if seen["receipts"]["original_required"]:
        if "original" not in seen:
            return "original", None
        if seen["original"]["file"] != "matched":
            return "hold", None
    return ("confirmed" if snap["transaction"] == "committed" else "rolled_back"), None


class Bridge:
    def __init__(self, proc):
        self.proc = proc
        self.frames = Queue(maxsize=32)
        Thread(target=self._pump, daemon=True).start()
        lock = sdk._locked()
        need(self.get(180) == {"op": "ready", "lock": lock["lock_sha256"],
                               "sdk": lock["version"]}, "SDK_LOCK")

    def _pump(self):
        while True:
            row = self.proc.stdout.readline(16385)
            self.frames.put(row)
            if not row or len(row) > 16384:
                return

    def get(self, seconds=60):
        try:
            raw = self.frames.get(timeout=seconds)
        except Empty:
            raise ValueError("SDK_TIMEOUT") from None
        need(raw and len(raw) <= 16384 and raw.endswith(b"\n"), "SDK_FAILED_CHECK_WORKER_LOG")
        return strict(raw)

    def send(self, frame):
        self.proc.stdin.write(canonical(frame) + b"\n")
        self.proc.stdin.flush()

    def run(self, doc, selector=scripted, *, indexed=False):
        trial = Inquiry(doc)
        self.send({"request": trial.view()["request"]})
        while trial.proposal is None:
            view = trial.view()
            need(canonical(self.get()) == canonical({"op": "choose", "view": view}), "OBSERVATION_MISMATCH")
            action, meter = selector(view, indexed=True) if indexed else selector(view)
            need((meter is None) == (selector is scripted), "PROVIDER_IDENTITY")
            need(action not in trial.seen, "DUPLICATE_READ")
            self.send({"action": action})
            need(self.get() == {"op": "execute", "action": action,
                                "id": view["request"]["id"]}, "TOOL_MISMATCH")
            result = trial.take(action, meter=meter)
            self.send({"result": result})
        need(self.get() == {"op": "done", "actions": [step["action"] for step in trial.steps]}, "SDK_TRACE")
        return trial.report(FIXTURE if selector is scripted else INDEXED if indexed else DEEPSEEK)


@contextmanager
def worker(python, folder):
    """Run a trusted, pre-checked venv. Keep the host and its credentials outside the SDK."""
    python, folder = Path(python), Path(folder).absolute()
    need(python.is_absolute() and python.name.lower() == "python.exe" and python.is_file()
         and (python.parent.parent / "pyvenv.cfg").is_file(), "SDK_PYTHON_REQUIRED")
    folder.mkdir(exist_ok=False)
    command = [str(python), "-E", "-s", "-B", "-X", "utf8", "-m", __package__ + ".worker", str(folder / "sdk")]
    with (folder / "worker.log").open("xb") as errors, subprocess.Popen(
            command, env=child_env(), cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=errors) as proc:
        try:
            bridge = Bridge(proc)
            yield bridge
            bridge.send({"op": "exit"})
            need(proc.wait(timeout=30) == 0, "SDK_EXIT")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
