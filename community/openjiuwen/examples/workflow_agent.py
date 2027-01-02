"""Standalone Agent example. Evaluate an opaque workflow packet without running any business tool."""
import argparse
from collections import defaultdict
from graphlib import TopologicalSorter
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys

LIMIT = 256 * 1024
POLICIES = ("independent", "linked")
REF = ("request", "target", "version")


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def check(valid):
    if not valid:
        raise ValueError("Invalid workflow exchange")


def fields(obj, *keys):
    check(type(obj) is dict and set(obj) == set(keys))


def alias(value):
    return type(value) is str and re.fullmatch("[a-z][0-9]{1,63}", value) is not None


def values(items, required=False):
    check(type(items) is dict and int(required) <= len(items) <= 12
          and all(alias(k) and alias(v) for k, v in items.items()))


def reference(item, current=False):
    check(alias(item["target"]) and (current or alias(item["request"]))
          and type(item["version"]) is int and 0 < item["version"] < 2**53)


def validate(packet):
    fields(packet, "schema", "version", "token", "steps")
    check(packet["schema"] == "runproof.workflow-packet.v1"
          and packet["version"] in (*POLICIES, "external-a", "external-b")
          and type(packet["token"]) is str and re.fullmatch("[0-9a-f]{64}", packet["token"]))
    steps = packet["steps"]
    check(type(steps) is list and 1 <= len(steps) <= 32)
    cases, parents, requests = {}, {}, set()
    for step in steps:
        fields(step, "case", "after")
        case, after = step["case"], step["after"]
        fields(case, "id", "system", *REF, "expected", "receipt", "history", "current")
        reference(case)
        key = case["id"]
        request = case["system"], case["request"]
        check(alias(key) and key not in cases and alias(case["system"]) and request not in requests)
        check(type(after) is list and len(after) < len(steps) and all(map(alias, after))
              and len(set(after)) == len(after))
        values(case["expected"], required=True)
        receipt, history, current = case["receipt"], case["history"], case["current"]
        if receipt is not None:
            fields(receipt, *REF)
            reference(receipt)
        if history is not None:
            check(type(history) is list and len(history) <= 12)
            for row in history:
                fields(row, *REF, "values")
                reference(row)
                values(row["values"])
        if current is not None:
            fields(current, "target", "version", "values")
            reference(current, current=True)
            values(current["values"])
        cases[key], parents[key] = case, after
        requests.add(request)
    check(all(set(after) <= cases.keys() for after in parents.values()))
    # Validate even when the caller selects the policy that ignores dependencies.
    return cases, parents, list(TopologicalSorter(parents).static_order())


def supported(case):
    """Confirm the original change only. A later version may legitimately differ."""
    receipt, history, now = case["receipt"], case["history"], case["current"]
    if not receipt or not history or len(history) != 1 or not now:
        return False
    if any(receipt[k] != case[k] or history[0][k] != case[k] for k in REF):
        return False
    expected = case["expected"]
    return (now["target"] == case["target"] and now["version"] >= case["version"]
            and expected.items() <= history[0]["values"].items()
            and expected.keys() <= now["values"].keys()
            and (now["version"] > case["version"] or expected.items() <= now["values"].items()))


def relate(cases):
    """Match version and receipt owners, then compare observed facts across readers."""
    owners = defaultdict(set)
    fields_by_object = defaultdict(set)
    observations = defaultdict(lambda: defaultdict(set))
    for key, case in cases.items():
        scope = case["system"], case["target"]
        fields_by_object[scope].update(case["expected"])
        owners[(*scope, case["version"])].add(key)
        if case["receipt"]:
            owners[(case["system"], *(case["receipt"][k] for k in REF))].add(key)
    for key, case in cases.items():
        for row in [*(case["history"] or []), case["current"]]:
            if row:
                scope = case["system"], row["target"]
                for name, value in row["values"].items():
                    if name in fields_by_object[scope]:
                        observations[(*scope, row["version"], name)][value].add(key)
    duplicates, conflicts = defaultdict(set), defaultdict(set)
    for group in owners.values():
        for key in group:
            duplicates[key].update(group - {key})
    for groups in observations.values():
        if len(groups) > 1:
            # The same reader can contradict its own historical snapshot.
            for value, readers in groups.items():
                disagree = set().union(*(ids for other, ids in groups.items() if other != value))
                for key in readers:
                    conflicts[key].update(disagree)
    return conflicts, duplicates


def respond(packet, policy):
    """Return one whole-task proposal with the specific evidence links behind every exception."""
    check(policy in POLICIES)
    cases, parents, order = validate(packet)
    check(packet["version"] not in POLICIES or packet["version"] == policy)
    raw = encode(packet)
    check(len(raw) <= LIMIT)
    linked = policy == "linked"
    conflicts, duplicates = relate(cases) if linked else ({}, {})
    rows = {}
    for key in order:
        blocked = [p for p in parents[key] if linked and rows[p]["status"] != "verified"]
        disputed, reused = sorted(conflicts.get(key, ())), sorted(duplicates.get(key, ()))
        status = "verified" if supported(cases[key]) else "unknown"
        if disputed:
            status = "conflict"
        elif reused:
            status = "duplicate"
        elif blocked:
            status = "blocked"
        rows[key] = dict(id=key, status=status, conflicts=disputed, duplicates=reused, blocked_by=blocked)
    decision = "confirm" if all(row["status"] == "verified" for row in rows.values()) else "hold"
    return {"schema": "runproof.workflow-answer.v1", "version": packet["version"],
            "packet_sha256": sha256(raw).hexdigest(), "decision": decision, "rows": [rows[k] for k in cases]}


def local(path):
    root = Path.cwd() / ".local"
    path = path.absolute()
    check(path.is_relative_to(root) and path != root and ".." not in path.parts
          and all(":" not in part for part in path.parts[1:]))
    for parent in path.parents:
        if parent == root.parent:
            break
        info = parent.lstat()
        check(stat.S_ISDIR(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return path


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("packet", type=Path)
    cli.add_argument("sha256")
    cli.add_argument("reply", type=Path)
    cli.add_argument("--policy", choices=POLICIES, required=True, action="append")
    args = cli.parse_args()
    try:
        check(len(args.policy) == 1)
        path = local(args.packet)
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
              and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with path.open("rb") as file:
            raw = file.read(LIMIT + 1)
        check(0 < len(raw) <= LIMIT and sha256(raw).hexdigest() == args.sha256)
        packet = json.loads(raw)
        check(encode(packet) == raw)
        reply = encode(respond(packet, args.policy[0]))
        check(len(reply) <= LIMIT)
        with local(args.reply).open("xb") as file:
            check(file.write(reply) == len(reply))
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        print("Invalid workflow, policy, digest or destination", file=sys.stderr)
        return 3
    print(json.dumps({"reply_sha256": sha256(reply).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
