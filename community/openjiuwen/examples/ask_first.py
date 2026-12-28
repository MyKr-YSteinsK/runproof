"""Run a public-only question worker and an in-memory file holder. No API, local server or account."""
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

if __package__:
    from . import one_read
    from .. import ask_evidence, clarify
else:
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here), str(here.parent)]
    import ask_evidence
    import clarify
    import one_read

desk = one_read.desk


def worker(state):
    """The one-file program needs only a public JSON object on stdin. Use an already trusted interpreter."""
    args = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(clarify.__file__).resolve())]
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR")}
    proc = subprocess.run(args, input=desk.encode(state), capture_output=True, timeout=15, env=env, check=True)
    result = json.loads(proc.stdout)
    desk.need(desk.encode(result) + b"\n" == proc.stdout.replace(b"\r\n", b"\n"), "WORKER_RESPONSE")
    return result


def exercise(book, pending, original, scenario):
    issued, = desk.issued(pending)
    request = desk.encode(pending["requests"][issued["file"]])
    scope = book, request, issued["to"], issued["reference"]
    labels = [["web", "A", "am"], ["web", "A", "pm"], ["shop", "A", "am"], ["shop", "B", "am"]]
    # Each trial has its own inventory and allowance. The worker never receives the source index.
    catalog = {"session": uuid4().hex, "fields": ["channel", "station", "period"], "rows": labels,
               "limit": 1 if scenario == "one_question" else 2}
    if scenario == "no_clue":
        catalog["rows"] = [labels[0]] * len(labels)
    number = 4 if scenario in ("shop", "unknown_channel") else 2

    def answer(step):
        if scenario == "refused":
            return clarify.reply(step, "refused")
        if scenario == "unknown_channel" and step["field"] == "channel":
            return clarify.reply(step, "unavailable")
        value = labels[number-1][catalog["fields"].index(step["field"])]
        return clarify.reply(step, "value", "outside" if scenario == "conflict" else value)

    def fetch(position):
        return original if position == number and scenario != "absent" else b'{"different":"record"}'

    report, picked = ask_evidence.resolve(scope, ["snapshot.json"] * len(labels), catalog, answer, fetch, chooser=worker)
    decision = report["selection"]
    missing = pending["missing"]
    if picked is not None:
        # A separate recipient uses the original register, never an assertion by the question worker.
        manifest = desk.manifest(issued["reference"], [1])
        _, expected = desk.resolve_reply(manifest, [pending])
        pin = desk.digest(picked)
        desk.need(expected == {desk.original_name(1): pin}, "RECEIPT_MISMATCH")
        missing = desk.advance(book, [pin], pending)["missing"]
    return {"scenario": scenario, "asked": [item["field"] for item in report["public"]["answers"]],
            "position": decision["position"], "reads": decision["reads"], "status": decision["status"],
            "missing": len(missing), "writes_authorized": False}


def example():
    with desk.ledger.verified_batch():
        args = one_read.setup()
        return [exercise(*args, name) for name in ("web", "shop", "one_question", "unknown_channel", "refused",
                                                   "conflict", "no_clue", "absent")]


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
