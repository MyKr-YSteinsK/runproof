"""Read a complete, pinned three- or six-cell comparison. Copy only the required evidence."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import subprocess

from demo import openjiuwen_score as six, prepare_openjiuwen as setup, rpf133_offline as three
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, read_bytes, strict
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _write

LIMIT = 1024 * 1024
ORIGINALS = ("events.jsonl", "order.sqlite", "ops.sqlite")


def raw(path):
    return read_bytes(_plain(path), LIMIT)


def check_sdk(python):
    need(python.is_absolute() and python.name.lower() == "python.exe" and python.is_file()
         and (python.parent.parent / "pyvenv.cfg").is_file(), "SDK_PYTHON_REQUIRED")
    info = setup.score(python, "check-environment", sdk=True)
    need(info.get("status") == "OPENJIUWEN_ENVIRONMENT_CHECKED"
         and info.get("lock_sha256") == setup.LOCK_PIN, "SDK_ENVIRONMENT_NOT_VERIFIED")


def start(folder, sdk):
    """The only operation that may issue a synthetic transaction. Never retry a failed launch."""
    if not sdk:
        return three.rehearse(folder)["projection_sha256"]
    with (folder.parent / "rehearsal.log").open("xb") as log:
        result = subprocess.run([str(sdk), "-E", "-s", "-B", "-X", "utf8", "-m",
                                 "demo.openjiuwen_score", "rehearse", str(folder)],
                                cwd=setup.ROOT, env=setup.child_env(), stdout=subprocess.PIPE, stderr=log, timeout=180)
    need(result.returncode == 0, "SIX_CELL_RUN_INCOMPLETE")
    output = strict(result.stdout)
    need(output["status"] == "OPENJIUWEN_SCORE_REHEARSED" and Path(output["folder"]) == folder,
         "SIX_CELL_RUN_IDENTITY")
    return output["report_sha256"]


def contents(folder, expected):
    need({p.name for p in _plain(folder).iterdir()} == set(expected), "UNEXPECTED_CASE_FILES")


class SourceFileError(ValueError):
    def __init__(self, name):
        super().__init__("SOURCE_FILES_CHANGED")
        self.name = name


def layout(engine):
    """Names for both copying a verified comparison and rebuilding an offline transfer."""
    need(engine in ("openjiuwen", "reference"), "SOURCE_ENGINE")
    names = ["index.html", "run/report.json", "run/manifest.json"]
    if engine == "openjiuwen":
        names.extend(["score.html", "run/framework/audit.json"])
    cells = [a + "-" + b for a, b in experiment.cell_keys(engine)]
    names.extend("run/cells/" + cell + "/" + name for cell in cells for name in ORIGINALS)
    return cells, names


def inventory(folder, engine, *, delivered):
    """Use fixed locations, never paths from the received report. Leave SDK caches at the sender."""
    cells, names = layout(engine)
    contents(folder / "run/cells", cells)
    for cell in cells:
        contents(folder / "run/cells" / cell, ORIGINALS)
    if delivered:
        contents(folder, {p.split("/")[0] for p in names})
        contents(folder / "run", {"cells"} | {p.split("/")[1] for p in names if p.startswith("run/")})
        if engine == "openjiuwen":
            contents(folder / "run/framework", {"audit.json"})
    files = {}
    for name in names:
        try:
            files[name] = raw(folder / name)
        except (ValueError, OSError) as exc:
            raise SourceFileError(name) from exc
    return files


def fingerprints(files):
    return {k: sha256(v).hexdigest() for k, v in files.items()}


@dataclass(frozen=True)
class Comparison:
    folder: Path
    report: dict
    pin: str
    files: dict
    delivered: bool

    @property
    def engine(self):
        return self.report["engine"]

    @property
    def events(self):
        return {name.split("/")[2]: data for name, data in self.files.items() if name.endswith("/events.jsonl")}

    def summary(self):
        keys = ("run_id", "engine", "report_sha256", "manifest_sha256", "sessions", "refused_config_proposals")
        return {k: self.report[k] for k in keys} | {"pin": self.pin, "files": fingerprints(self.files)}

    def recheck(self):
        need(inventory(self.folder, self.engine, delivered=self.delivered) == self.files, "SOURCE_CHANGED")

    def copy(self, destination):
        destination.mkdir()
        for name, data in self.files.items():
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _write(path, data)
        need(inventory(destination, self.engine, delivered=True) == self.files, "SOURCE_COPY")


def verified(folder, expected, *, delivered=None):
    """Check the independent anchor first, then use the original verifier for the entire comparison."""
    folder = experiment.scope(folder)
    need(isinstance(expected, str) and PIN.fullmatch(expected), "SOURCE_PIN_FORMAT")
    recorded = strict(raw(folder / "run/report.json"))
    engine = recorded["engine"]
    need(engine in ("openjiuwen", "reference"), "SOURCE_ENGINE")
    if engine == "openjiuwen":
        body = {k: v for k, v in recorded.items() if k != "report_sha256"}
        need(expected == recorded["report_sha256"] == digest(body), "WRONG_SOURCE")
    else:
        _, text, _ = three.checked_page(folder / "index.html")
        page = strict(text.encode("utf8"))
        need(expected == page["projection_sha256"] == digest(page["projection"])
             and page["projection"]["original_result_sha256"] == recorded["report_sha256"], "WRONG_SOURCE")
    files = inventory(folder, engine, delivered=delivered is not None)
    if delivered is not None:
        need(isinstance(delivered, dict) and set(files) == set(delivered), "SOURCE_FILES_CHANGED")
        for name, value in fingerprints(files).items():
            if delivered[name] != value:
                raise SourceFileError(name)
    if engine == "openjiuwen":
        result = six.verify_folder(folder, expected)
        need(result["report_file_sha256"] == sha256(files["run/report.json"]).hexdigest(), "SOURCE_CHANGED")
    else:
        result = three.verify_page(folder / "index.html", folder / "run")
        need(result["projection_sha256"] == expected, "SOURCE_CHANGED")
    # Read the verified report's after-close order snapshots, not just the score card.
    need(canonical(recorded) == files["run/report.json"] and recorded["manifest_sha256"] ==
         sha256(files["run/manifest.json"]).hexdigest(), "SOURCE_CHANGED")
    checked = Comparison(folder, recorded, expected, files, delivered is not None)
    checked.recheck()
    return checked
