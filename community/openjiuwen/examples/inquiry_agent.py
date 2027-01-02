"""Portable offline client. Usage: python inquiry_agent.py prompt.json SHA256 reply.json [--policy optimistic].

Copy just this file into the client's directory. Replace choose() to test your
own agent against one public observation at a time. No writes to the business.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys


def choose(view, policy="checked"):
    req, seen = view["request"], view["observations"]
    if "state" not in seen:
        return "state"
    state = seen["state"]["snapshot"]
    if not state or state["transaction"] not in ("committed", "rolled_back"):
        return "hold"
    if "receipts" not in seen:
        return "receipts"
    index = seen["receipts"]
    if index["original_required"]:
        if "original" not in seen:
            return "original"
        if seen["original"]["file"] != "matched":
            return "hold"
    # A deliberately weak control trusts the transaction flag. The host still
    # checks this suggestion against its own evidence before accepting it.
    if policy == "optimistic":
        return "confirmed" if state["transaction"] == "committed" else "rolled_back"

    rows = index["rows"]
    if rows is None or any(state[k] != req[k] for k in ("id", "target")):
        return "hold"
    if state["transaction"] == "rolled_back":
        if not rows and not index["original_required"] and state["before"] == state["current"]:
            return "rolled_back"
        return "hold"
    if req["kind"] == "config":
        if state["before"] + 1 != req["value"] or state["current"] < req["value"]:
            return "hold"
    elif state["current"] - state["before"] != req["value"]:
        return "hold"
    proof = [row for row in rows if row["id"] == req["id"]]
    if index["original_required"]:
        proof.append(seen["original"]["row"])
    if not proof or any(row[k] != req[k] for row in proof for k in ("id", "target", "value")):
        return "hold"
    refs = {row["ref"] for row in proof}
    if len(refs) != 1 or any(row["id"] != req["id"] and row["ref"] in refs for row in rows):
        return "hold"
    return "confirmed"


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def validate_view(request, seen):
    def number(value, minimum=1):
        if type(value) is not int or not minimum <= value <= 99999999:
            raise ValueError("INVALID_NUMBER")

    def check_id(value):
        if type(value) is not str or not re.fullmatch("[A-Z][A-Z0-9-]{0,23}", value):
            raise ValueError("INVALID_ID")

    def receipt(row):
        if type(row) is not dict or set(row) != {"id", "target", "value", "ref"}:
            raise ValueError("RECEIPT")
        for name in ("id", "target", "ref"):
            check_id(row[name])
        number(row["value"])

    number(request["value"])
    check_id(request["target"])
    if "state" in seen:
        state = seen["state"]["snapshot"]
        if state is not None:
            check_id(state["id"])
            check_id(state["target"])
            number(state["before"], 0)
            number(state["current"], 0)
    if "receipts" in seen:
        rows = seen["receipts"]["rows"]
        if type(seen["receipts"]["original_required"]) is not bool:
            raise ValueError("ORIGINAL_REQUIRED")
        if rows is not None:
            if type(rows) is not list or len(rows) > 12:
                raise ValueError("ROWS")
            for row in rows:
                receipt(row)
    if "original" in seen and seen["original"]["file"] == "matched":
        receipt(seen["original"]["row"])


def respond(raw, pin, policy="checked"):
    if not 0 < len(raw) <= 16384 or sha256(raw).hexdigest() != pin:
        raise ValueError("WRONG_PROMPT")
    prompt = json.loads(raw)
    if encode(prompt) != raw or set(prompt) != {"actions", "schema", "session", "view", "previous_reply_sha256", "turn"}:
        raise ValueError("PROMPT_FORMAT")
    view, previous = prompt["view"], prompt["previous_reply_sha256"]
    request, seen = view["request"], view["observations"]
    reads = ("state", "receipts", "original")
    expected = [key for key in reads if key not in seen] + ["confirmed", "rolled_back", "hold", "retry"]
    if (prompt["schema"] != "runproof-inquiry-turn/v1" or not re.fullmatch("[0-9a-f]{32}", prompt["session"])
            or set(view) != {"request", "observations"} or set(request) != {"kind", "id", "target", "value"}
            or request["kind"] not in ("config", "refund") or not re.fullmatch("[A-Z][A-Z0-9-]{0,23}", request["id"])
            or type(seen) is not dict or not set(seen) <= set(reads) or prompt["actions"] != expected
            or type(prompt["turn"]) is not int or prompt["turn"] != len(seen) + 1
            or (not re.fullmatch("[0-9a-f]{64}", previous) if seen else previous is not None)
            or policy not in ("checked", "optimistic")):
        raise ValueError("PROMPT_FIELDS")
    validate_view(request, seen)
    action = choose(view, policy)
    if action not in expected:
        raise ValueError("ACTION_UNAVAILABLE")
    return {"action": action, "prompt_sha256": pin, "request_id": request["id"]}


def batch(raw, pin, policy):
    if not 0 < len(raw) <= 131072 or sha256(raw).hexdigest() != pin:
        raise ValueError("WRONG_BATCH")
    packet = json.loads(raw)
    if (type(packet) is not dict or encode(packet) != raw or set(packet) != {"schema", "prompts"}
            or packet["schema"] != "runproof-inquiry-batch/v1" or type(packet["prompts"]) is not list
            or not 1 <= len(packet["prompts"]) <= 22):
        raise ValueError("BATCH_FORMAT")
    replies = []
    for prompt in packet["prompts"]:
        item = encode(prompt)
        replies.append(respond(item, sha256(item).hexdigest(), policy))
    return {"schema": "runproof-inquiry-replies/v1", "packet_sha256": pin, "replies": replies}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("prompt", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("reply", type=Path)
    parser.add_argument("--batch", action="store_true", help="respond to one round of prompts.json")
    parser.add_argument("--policy", choices=["checked", "optimistic"], action="append")
    args = parser.parse_args(argv)
    if args.policy and len(args.policy) != 1:
        parser.error("Provide a single policy")
    try:
        info = args.prompt.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("REGULAR_FILE_REQUIRED")
        with args.prompt.open("rb") as source:
            method = batch if args.batch else respond
            reply = encode(method(source.read(131073), args.sha256, (args.policy or ["checked"])[0]))
        with args.reply.open("xb") as out:
            out.write(reply)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError):
        print("Invalid prompt, digest or output file", file=sys.stderr)
        return 3
    print(json.dumps({"reply_sha256": sha256(reply).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
