"""The sole live entry consumes generated cases only, even when called from the CLI."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
from time import monotonic

from demo.prepare_openjiuwen import local
from . import budget
from .bridge import ROOT, worker
from .samples import sample
from .sources import canonical, digest, need


class Once(argparse.Action):
    """Reject replacement of an earlier evidence input or destination."""
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} cannot be repeated")
        setattr(namespace, self.dest, values)


def write_new(path, obj):
    raw = canonical(obj)
    with Path(path).open("xb") as file:
        need(file.write(raw) == len(raw), "INCOMPLETE_WRITE")
        file.flush()
        os.fsync(file.fileno())
    return digest(obj)


def make_dir(folder):
    relative = Path(folder).absolute().relative_to(ROOT)
    need(len(relative.parts) >= 2 and relative.parts[0] == ".local" and ".." not in relative.parts, "OUTPUT_SCOPE")
    out = local(ROOT, relative)
    out.mkdir(parents=True, exist_ok=False)
    return out


def measured(bridge, items, out, run, indexed=False):
    for idx, (scenario, seed) in enumerate(items, 1):
        source = sample(scenario, seed)
        key = f"{idx:02}"
        source_pin = write_new(out / f"{key}.source.json", source)
        started = monotonic()
        try:
            report = bridge.run(source, run.choose, indexed=indexed) if run else bridge.run(source)
        except Exception as error:
            # No response text, API exception detail, or model-generated data is printed.
            write_new(out / f"{key}.error.json", {"outcome": "ERROR", "source_sha256": source_pin,
                                                "stop": type(error).__name__})
            raise
        elapsed = round((monotonic() - started) * 1000)
        pin = write_new(out / f"{key}.report.json", report)
        yield {"case": key, "source_sha256": source_pin, "report_sha256": pin, "elapsed_ms": elapsed,
               "engine": report["engine"], "actions": [s["action"] for s in report["steps"]],
               "decision": report["assessment"]["decision"], "reason": report["assessment"]["reason"]}


@contextmanager
def with_meter(pin, limit, output):
    meter = None
    try:
        with budget.batch(pin, limit) as meter:
            yield meter
    finally:
        if meter is not None:
            write_new(output / "private-budget.json", {
                "day": meter.day, "requests_reserved": meter.count, "peak_nano_cny_settled": meter.spent,
                "before_nano_cny": meter.before, "after_nano_cny": meter.after, "stopped": meter.stopped})


def run_samples(bridge, items, output, *, live=False, pin=None, limit=None, indexed=False):
    need(1 <= len(items) <= 2, "ONE_OR_TWO_CASES")
    for case, seed in items:
        sample(case, seed)
    if live:
        need(pin and limit == 4 * len(items), "EXPLICIT_BUDGET_REQUIRED")
        with with_meter(pin, limit, output) as meter:
            rows = list(measured(bridge, items, output, meter, indexed))
    else:
        need(pin is None and limit is None and not indexed, "OFFLINE_BUDGET_ARGUMENT")
        rows = list(measured(bridge, items, output, None))
    write_new(output / "summary.json", rows)
    return rows


def invoke(python, folder, items, **opts):
    output = make_dir(folder)
    with worker(python, output / "framework") as bridge:
        return run_samples(bridge, items, output, **opts)
