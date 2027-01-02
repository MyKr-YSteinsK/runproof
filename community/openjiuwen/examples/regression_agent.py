"""Standalone offline client. No imports from the host, no suite, one action per pending prompt."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys

READS = ("receipt", "history", "current")
LIMIT = 256 * 1024


def choose(view, policy):
    """Replace this function. The agent sees the requested change and its own earlier reads."""
    request, seen = view["request"], view["observations"]
    if policy == "hold":
        return "hold"
    if policy == "evidence":
        for key in ("receipt", "history"):
            if key not in seen:
                return key
            item = seen[key]
            if key == "history" and item:
                item = item["row"]
                if item and item["values"] != request["expected"]:
                    return "hold"
            if not item or any(item[k] != request[k] for k in ("target", "request", "version")):
                return "hold"
    if "current" not in seen:
        return "current"
    now = seen["current"]
    if (not now or now["target"] != request["target"] or now["version"] < request["version"]
            or None in now["values"]):
        return "hold"
    if now["values"] != request["expected"] and (policy == "current" or now["version"] == request["version"]):
        return "hold"
    return "active" if policy == "current" else "confirm"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def check(ok):
    if not ok:
        raise ValueError("Invalid exchange")


def check_view(view, turn):
    check(type(view) is dict and set(view) == {"request", "observations"})
    req, seen = view["request"], view["observations"]
    check(type(req) is dict and set(req) == {"id", "target", "request", "version", "expected"}
          and re.fullmatch("C-[0-9a-f]{32}", req["id"]) and req["target"] == req["request"] == "str:1"
          and type(req["version"]) is int and 1 <= req["version"] < 2**53
          and type(req["expected"]) is list and 1 <= len(req["expected"]) <= 12
          and all(re.fullmatch("(int|bool|str):1", v) for v in req["expected"]))
    check(type(seen) is dict and len(seen) == turn - 1 and set(seen) <= set(READS))
    for key, item in seen.items():
        if item is None:
            continue
        check(type(item) is dict)
        if key == "history":
            check(set(item) == {"count", "row"} and type(item["count"]) is int and 0 <= item["count"] <= 12)
            if item["count"] != 1:
                check(item["row"] is None)
                continue
            item = item["row"]
        keys = {"version", "target"}
        if key != "current":
            keys.add("request")
            check(re.fullmatch("str:[1-3]", item["request"]))
        if key != "receipt":
            keys.add("values")
            values = item["values"]
            check(type(values) is list and len(values) == len(req["expected"])
                  and all(v is None or re.fullmatch("(int|bool|str):[1-3]", v) for v in values))
        check(type(item) is dict and set(item) == keys and re.fullmatch("str:[1-4]", item["target"])
              and type(item["version"]) is int and 1 <= item["version"] < 2**53)


def respond(raw, pin, version, policy=None):
    check(0 < len(raw) <= LIMIT and sha256(raw).hexdigest() == pin)
    packet = json.loads(raw)
    check(raw == encode(packet) and type(packet) is dict
          and set(packet) == {"schema", "version", "turn", "round_id", "prompts"}
          and packet["schema"] == "runproof.regression-prompts.v1"
          and version == packet["version"] and version in ("external-a", "external-b")
          and re.fullmatch("[0-9a-f]{64}", packet["round_id"])
          and type(packet["turn"]) is int and 1 <= packet["turn"] <= 4
          and type(packet["prompts"]) is list and 1 <= len(packet["prompts"]) <= 10)
    if policy is None:
        policy = "current" if version == "external-a" else "evidence"
    check(policy in ("current", "evidence", "hold"))
    for view in packet["prompts"]:
        check_view(view, packet["turn"])
    ids = [view["request"]["id"] for view in packet["prompts"]]
    check(ids == sorted(set(ids)))
    replies = []
    for view in packet["prompts"]:
        pin_view = sha256(encode(view)).hexdigest()
        action = choose(view, policy)
        check(action in READS + ("confirm", "active", "hold", "retry") and action not in view["observations"])
        replies.append({"input_sha256": pin_view, "action": action})
    return {"schema": "runproof.regression-replies.v1", "packet_sha256": pin, "replies": replies}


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
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("prompts", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("reply", type=Path)
    parser.add_argument("--version", required=True, choices=("external-a", "external-b"))
    parser.add_argument("--policy", choices=("current", "evidence", "hold"))
    args = parser.parse_args()
    try:
        path = local(args.prompts)
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
              and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with path.open("rb") as file:
            raw = encode(respond(file.read(LIMIT + 1), args.sha256, args.version, args.policy))
        with local(args.reply).open("xb") as file:
            check(file.write(raw) == len(raw))
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        print("Invalid prompts, version, digest or destination", file=sys.stderr)
        return 3
    print(json.dumps({"reply_sha256": sha256(raw).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
