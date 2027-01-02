"""SDK selection over configuration facts and offline import of independently checked decisions."""
import argparse
import json
from pathlib import Path
import sys

from demo import inquiry_practice as files
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from . import bridge, comparison, practice, session, ticket
from .sources import canonical, digest, fields, need, read, strict


def _config_steps(run, channel, choose):
    """Only deliver a read after the SDK has requested that tool for this particular request."""
    actions, inputs = [], []
    request = None

    def select(view):
        nonlocal request
        fields(view, "request", "observations")
        observed = view["observations"]
        if not actions:
            request = view["request"]
            need(request["kind"] == "config_save" and observed == {}, "CONFIG_START")
            channel.send({"op": "config_inquiry", "request": request})
        else:
            need(len(actions) <= 3 and set(observed) == set(actions), "CONFIG_FEEDBACK")
            channel.send({"result": observed[actions[-1]]})
        need(canonical(channel.get()) == canonical({"op": "choose", "view": view}), "OBSERVATION_MISMATCH")
        inputs.append(digest(view))
        action = choose(view)
        need(action in ("receipt", "history", "current", "confirmed", "rolled_back", "hold")
             and action not in actions, "CONFIG_ACTION")
        channel.send({"action": action})
        need(channel.get() == {"op": "execute", "action": action, "id": request["id"]}, "TOOL_MISMATCH")
        actions.append(action)
        return action

    report = run(select)
    need(actions and report["proposal"] == actions[-1] and report["request"] == request
         and [s["action"] for s in report["steps"]] == actions
         and [s["input_sha256"] for s in report["steps"]] == inputs, "CONFIG_TRANSCRIPT")
    channel.send({"result": {"recorded": actions[-1], "writes_authorized": False}})
    need(channel.get() == {"op": "done", "actions": actions}, "SDK_TRACE")
    return report


def config_investigation(run, *, sdk_python, output):
    from integrations.config_center.inquiry_facts import choose

    with bridge.worker(sdk_python, Path(output) / "framework") as channel:
        return _config_steps(run, channel, choose)


def pair_routes(pair, summary, sha256):
    """Verify both measured reports and meters before projecting their actions onto neutral v1 routes."""
    group = practice.study()
    return [route for route, _ in verified_pair(group, pair, summary, sha256)]


def verified_pair(group, pair, summary, sha256):
    need(type(pair) is int and 1 <= pair <= len(group), "PAIR_NUMBER")
    path = files._path(summary)
    require_received_directory(bridge.ROOT, path.parent)
    raw = read_saved_file(path, 4096)
    entries = strict(raw)
    need(canonical(entries) == raw and digest(entries) == sha256, "PAIR_PIN")
    need(type(entries) is list and len(entries) == 2, "PAIR_INCOMPLETE")
    spec = comparison.protocol(True)["trials"]
    ids, routes = set(), []
    for offset, entry in enumerate(entries):
        fields(entry, "case", "source_sha256", "report_sha256", "elapsed_ms", "engine",
               "actions", "decision", "reason")
        key = f"{offset + 1:02}"
        index = (pair - 1) * 2 + offset
        case = group[index % len(group)]
        row = spec[index]
        src = files._read(path.parent / f"{key}.source.json", entry["source_sha256"])
        report = files._read(path.parent / f"{key}.report.json", entry["report_sha256"])
        need(entry["case"] == key and canonical(src) == canonical(case.source)
             and entry["engine"] == report.get("engine") == comparison.engine_for(row), "PAIR_SOURCE")
        ticket.replay(src, report, ids)
        need(type(entry["elapsed_ms"]) is int and 0 <= entry["elapsed_ms"] <= 360000
             and entry["actions"] == [s["action"] for s in report["steps"]]
             and entry["decision"] == report["assessment"]["decision"]
             and entry["reason"] == report["assessment"]["reason"], "PAIR_SUMMARY")
        routes.append((case.route(entry["actions"]), report))
    return routes


def handoff(group, route, supplement=None):
    """Reconcile two distinct synthetic trials. No claim of real-world request continuity."""
    from integrations.langgraph.review import run_review

    updated = None

    def inspect():
        original = practice.verify(group, route)
        return {"route_sha256": digest(original), "decision": original["assessment"]["decision"],
                "manual_review": [original["request"]["id"]] if original["assessment"]["review"] else []}

    def confirm(pending):
        nonlocal updated
        need(pending["requests"] == [route["request"]["id"]], "WRONG_HANDOFF")
        checked = practice.verify(group, supplement)
        previous = practice.choose(group, route["trial"]).source
        replacement = practice.choose(group, checked["trial"]).source
        need(previous["original_sha256"] and read(previous, "original")["file"] in ("missing", "different_export")
             and read(replacement, "original")["file"] == "matched"
             and canonical(previous | {"original": replacement["original"]}) == canonical(replacement)
             and checked["assessment"]["decision"] == "confirmed", "WRONG_SUPPLEMENT")
        updated = {"route_sha256": digest(checked), "decision": checked["assessment"]["decision"],
                   "trial": checked["trial"], "source_sha256": checked["source_sha256"],
                   "original_sha256": previous["original_sha256"]}
        return True

    result = run_review(inspect, confirm if supplement is not None else None)
    need(supplement is None or result["handoff_acknowledged"], "NO_PENDING_HANDOFF")
    return {**result, "supplement": updated, "writes_authorized": False, "trial": route["trial"],
            "source_sha256": route["source_sha256"], "issuer_verified": False,
            "scope": "synthetic-condition-comparison", "new_provider_requests": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    pair = commands.add_parser("pair", allow_abbrev=False)
    pair.add_argument("--pair", type=int, action=session.Once, required=True)
    pair.add_argument("--summary", nargs=2, action=session.Once, required=True, metavar=("FILE", "SHA256"))
    pair.add_argument("--out", type=Path, action=session.Once, required=True)
    review = commands.add_parser("handoff", allow_abbrev=False)
    review.add_argument("--route", nargs=2, action=session.Once, required=True, metavar=("FILE", "SHA256"))
    review.add_argument("--supplement", nargs=2, action=session.Once, metavar=("FILE", "SHA256"))
    args = parser.parse_args(argv)
    try:
        if args.command == "pair":
            routes = pair_routes(args.pair, *args.summary)
            dest = files._fresh(args.out)
            written = {}
            for route in routes:
                folder = dest / f"{route['trial']:02}"
                folder.mkdir()
                path = folder / "route.json"
                written[str(path)] = session.write_new(path, route)
            result = {"status": "PAIR_RECHECKED", "summary_sha256": args.summary[1],
                      "files": written, "new_provider_requests": 0, "writes_authorized": False,
                      "issuer_verified": False}
        else:
            result = handoff(practice.study(), files._read(*args.route),
                             files._read(*args.supplement) if args.supplement else None)
    except (OSError, ValueError, RuntimeError, ImportError, TypeError, KeyError, IndexError) as error:
        reason = "LANGGRAPH_NOT_INSTALLED" if isinstance(error, ImportError) else files.error_code(error)
        print(json.dumps({"status": "ERROR", "reason": reason}), file=sys.stderr)
        return 3
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
