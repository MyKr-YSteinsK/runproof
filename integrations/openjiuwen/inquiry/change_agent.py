"""Compare a current-only rule with a read-only, version-aware investigation."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys

from demo.inquiry_lab import change_file
from demo.inquiry_practice import _fresh, error_code
from integrations.jiuwenswarm.saved_files import require_received_directory
from . import bridge, changes
from .session import Once, write_new
from .sources import canonical, digest, need


def observations(case, number):
    """Assign labels lazily. No field names, proposed decisions or hidden reads in the SDK."""
    labels = {}
    keys = sorted(case["expected"])

    def label(key, value):
        table = labels.setdefault(key, {})
        index = table.setdefault((type(value), value), len(table) + 1)
        return f"{type(value).__name__}:{index}"

    def values(row):
        return [label(i, row[k]) if k in row else None for i, k in enumerate(keys)]

    def identity(row):
        return {"request": label("request", row["request"]), "target": label("target", row["target"]),
                "version": row["version"]}

    def read(name):
        row = case[name]
        if row is None:
            return None
        if name == "receipt":
            return identity(row)
        if name == "history":
            match = None
            if len(row) == 1:
                match = {**identity(row[0]), "values": values(row[0]["values"])}
            return {"count": len(row), "row": match}
        need(name == "current", "UNKNOWN_READ")
        return {"target": label("target", row["target"]), "version": row["version"],
                "values": values(row["values"])}

    request = {"id": f"C-{number}", **identity(case), "expected": values(case["expected"])}
    return request, read


def choose(request, seen, *, current_only):
    """The baseline trusts today's values. The investigator first needs evidence of the original save."""
    if not current_only:
        if "receipt" not in seen:
            return "receipt"
        receipt = seen["receipt"]
        if not receipt or any(receipt[k] != request[k] for k in ("request", "target", "version")):
            return "hold"
        if "history" not in seen:
            return "history"
        history = seen["history"]
        row = history and history["row"]
        if not row or any(row[k] != v for k, v in receipt.items()) or row["values"] != request["expected"]:
            return "hold"
    if "current" not in seen:
        return "current"
    current = seen["current"]
    if (not current or current["target"] != request["target"] or current["version"] < request["version"]
            or None in current["values"]):
        return "hold"
    if current["values"] != request["expected"]:
        return "hold" if current_only or current["version"] == request["version"] else "confirm"
    return "active" if current_only else "confirm"


def investigate(case, number, *, current_only=False, channel=None):
    request, read = observations(case, number)
    seen, actions, steps = {}, [], []
    if channel is not None:
        channel.send({"op": "config_inquiry", "request": request})
    while True:
        view = {"request": request, "observations": seen}
        if channel is not None:
            need(canonical(channel.get()) == canonical({"op": "choose", "view": view}), "OBSERVATION_MISMATCH")
        action = choose(request, seen, current_only=current_only)
        need(action not in seen and len(actions) < 4, "ACTION_LIMIT")
        # The existing versioned-save SDK tool spells the host's confirm proposal 'confirmed'.
        wire = "confirmed" if action == "confirm" else action
        actions.append(wire)
        if channel is not None:
            channel.send({"action": wire})
            need(channel.get() == {"op": "execute", "action": wire, "id": request["id"]}, "TOOL_MISMATCH")
        done = action in ("confirm", "active", "hold")
        result = {"recorded": wire, "writes_authorized": False} if done else read(action)
        steps.append({"action": action, "input_sha256": digest(view), "result": result})
        if channel is not None:
            channel.send({"result": result})
        if done:
            break
        seen[action] = result
    if channel is not None:
        need(channel.get() == {"op": "done", "actions": actions}, "SDK_TRACE")
    return {"request": request, "steps": steps, "proposal": action,
            "review": changes.evaluate(case | {"proposal": action})}


def run(body, *, sdk_python=None, output=None):
    need(type(body) is dict and body.get("schema") == changes.INPUT, "INPUT_REQUIRED")
    cases = changes.command(body)["input"]["cases"]
    if sdk_python is not None:
        from demo.refund_case_source import check_sdk
        check_sdk(sdk_python)
        directory = require_received_directory(bridge.ROOT, output)
        context = bridge.worker(sdk_python, directory / "framework")
    else:
        context = nullcontext()
    with context as channel:
        rows = [{"id": c["id"], "baseline": investigate(c, i, current_only=True),
                 "agent": investigate(c, i, channel=channel)} for i, c in enumerate(cases, 1)]

    def totals(side):
        return {k: sum(row[side]["review"]["assessment"] == k for row in rows)
                for k in ("supported", "blocked", "unnecessary_hold")} | {
                    "reads": sum(len(row[side]["steps"]) - 1 for row in rows)}

    return {"schema": "runproof.change-agent.v1", "input_sha256": digest(body), "rows": rows,
            "engine": "openjiuwen/rules" if sdk_python else "rules",
            "summary": {side: totals(side) for side in ("baseline", "agent")},
            "new_provider_requests": 0, "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--examples", action="store_true")
    source.add_argument("--input", nargs=2, action=Once, metavar=("FILE", "SHA256"))
    parser.add_argument("--out", type=Path, action=Once, required=True)
    parser.add_argument("--sdk-python", type=Path, action=Once)
    args = parser.parse_args(argv)
    try:
        if args.examples:
            body = changes.command({"changes": "examples"})["input"]
        else:
            body = change_file(*args.input)
        output = _fresh(args.out)
        result = run(body, sdk_python=args.sdk_python, output=output)
        path = output / "agent.json"
        pin = write_new(path, result)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, subprocess.SubprocessError, OverflowError) as error:
        print(json.dumps({"error": error_code(error)}), file=sys.stderr)
        return 3
    print(json.dumps({k: v for k, v in result.items() if k != "rows"} | {"file": str(path), "sha256": pin}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
