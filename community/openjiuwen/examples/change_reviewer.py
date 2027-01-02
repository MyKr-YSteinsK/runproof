"""Standalone offline client. Give this program only prompts.json, its SHA-256 and a fresh reply path."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys


def choose(view, policy="guided"):
    """Replace this decision function to connect your own agent. It never receives the audit report."""
    req, seen = view["request"], view["observations"]
    if policy == "stop":
        return "hold"
    order = ["receipt", "history", "current"]
    focus = view["challenge"]
    if policy == "guided" and focus in order:
        order.remove(focus)
        order.insert(0, focus)
    for source in order:
        if source not in seen:
            return source
        row = seen[source]
        if not row:
            return "hold"
        if source == "history":
            row = row["row"]
            if not row or row["values"] != req["expected"]:
                return "hold"
        if row["target"] != req["target"]:
            return "hold"
        if source == "current":
            if row["version"] < req["version"] or None in row["values"]:
                return "hold"
            if row["version"] == req["version"] and row["values"] != req["expected"]:
                # A same-version conflict must be demonstrated, even if the current view looks wrong.
                return "history" if "history" not in seen else "hold"
        elif row["request"] != req["request"] or row["version"] != req["version"]:
            return "hold"
    return "confirm"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def respond(raw, pin, policy="guided"):
    if not 0 < len(raw) <= 262144 or sha256(raw).hexdigest() != pin:
        raise ValueError("DIGEST")
    packet = json.loads(raw)
    if (type(packet) is not dict or raw != encode(packet) or set(packet) != {"schema", "session", "prompts"}
            or packet["schema"] != "runproof.change-prompts.v1" or not re.fullmatch("[a-f0-9]{32}", packet["session"])
            or type(packet["prompts"]) is not list or not 1 <= len(packet["prompts"]) <= 32
            or policy not in ("guided", "fixed", "stop")):
        raise ValueError("PACKET")
    replies = []
    for view in packet["prompts"]:
        if (set(view) != {"request", "original", "challenge", "observations"}
                or view["challenge"] not in ("receipt", "history", "current", "retry", "hold")
                or view["original"] not in ("active", "confirm", "hold", "retry")
                or type(view["observations"]) is not dict
                or not set(view["observations"]) <= {"receipt", "history", "current"}):
            raise ValueError("VIEW")
        replies.append({"input_sha256": sha256(encode(view)).hexdigest(), "action": choose(view, policy)})
    return {"schema": "runproof.change-replies.v1", "packet_sha256": pin, "replies": replies}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("prompts", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("reply", type=Path)
    parser.add_argument("--policy", choices=("guided", "fixed", "stop"), default="guided")
    args = parser.parse_args()
    try:
        info = args.prompts.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("FILE")
        with args.prompts.open("rb") as f:
            raw = encode(respond(f.read(262145), args.sha256, args.policy))
        with args.reply.open("xb") as f:
            f.write(raw)
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        print("Invalid prompts, digest or destination", file=sys.stderr)
        return 3
    print(json.dumps({"reply_sha256": sha256(raw).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
