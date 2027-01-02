"""One public packet per turn. The host never loads a client's source or executes its commands."""
import argparse
import json
from pathlib import Path
from secrets import SystemRandom
import sys
from uuid import uuid4

from demo.inquiry_practice import _fresh, _read, error_code
from integrations.openjiuwen.inquiry import lab, practice
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need

PRIVATE = "runproof-inquiry-batch-private/v1"
PUBLIC = "runproof-inquiry-batch/v1"
REPLY = "runproof-inquiry-replies/v1"


def start(group, previous=None):
    numbers = [r["trial"] for r in previous["rows"]] if previous else [c.number for c in group]
    SystemRandom().shuffle(numbers)
    return {"schema": PRIVATE, "previous": previous, "complete": [], "pending": [
        practice.issue(practice.choose(group, n), uuid4().hex, [])["private.json"] for n in numbers]}


def public(group, state):
    fields(state, "schema", "previous", "complete", "pending")
    need(state["schema"] == PRIVATE and type(state["complete"]) is list and type(state["pending"]) is list
         and 0 < len(state["pending"]) <= len(group), "SESSION")
    previous = state["previous"]
    if previous is not None:
        lab.verify(group, previous)
    target = [row["trial"] for row in previous["rows"]] if previous else [c.number for c in group]
    prompts = []
    numbers = [practice.verify(group, route)["trial"] for route in state["complete"]]
    for private in state["pending"]:
        case = practice.choose(group, private["trial"])
        original = practice.issue(case, private["nonce"], private["reads"])
        need(canonical(private) == canonical(original["private.json"]), "SESSION")
        prompts.append(original["prompt.json"])
        numbers.append(case.number)
    need(sorted(numbers) == sorted(target) and len({p["turn"] for p in prompts}) == 1, "INCOMPLETE_BATCH")
    return {"schema": PUBLIC, "prompts": prompts}


def advance(group, state, replies):
    packet = public(group, state)
    fields(replies, "schema", "packet_sha256", "replies")
    rows = replies["replies"]
    need(replies["schema"] == REPLY and replies["packet_sha256"] == digest(packet)
         and type(rows) is list and len(rows) == len(state["pending"]), "INCOMPLETE_OR_STALE_REPLY")
    pending, complete = [], list(state["complete"])
    for private, prompt, answer in zip(state["pending"], packet["prompts"], rows, strict=True):
        result = practice.advance(group, private, prompt, answer)
        if "route.json" in result:
            complete.append(result["route.json"])
        else:
            pending.append(result["private.json"])
    if pending:
        return {**state, "complete": complete, "pending": pending}
    return lab.attach(group, sorted(complete, key=lambda r: r["trial"]), previous=state["previous"])


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--start", action="store_true")
    mode.add_argument("--previous", action=Once, nargs=2, metavar=("LAB", "SHA256"))
    mode.add_argument("--resume", action=Once, nargs=2, metavar=("PRIVATE", "SHA256"))
    cli.add_argument("--reply", action=Once, nargs=2, metavar=("REPLIES", "SHA256"))
    cli.add_argument("--out", required=True, action=Once, type=Path)
    args = cli.parse_args(argv)
    try:
        need(bool(args.reply) == bool(args.resume), "RESUME_WITH_REPLY")
        group = practice.study()
        if args.resume:
            result = advance(group, _read(*args.resume), _read(*args.reply))
        else:
            prior = lab.verify(group, _read(*args.previous)) if args.previous else None
            result = start(group, prior)
        if result["schema"] == PRIVATE:
            packet = public(group, result)
            folder = _fresh(args.out)
            status = {"pending": len(result["pending"]), "share_only": "prompts.json",
                      "private_sha256": write_new(folder / "private.json", result),
                      "packet_sha256": write_new(folder / "prompts.json", packet)}
        else:
            folder = _fresh(args.out)
            status = lab.summary(group, result) | {"lab_sha256": write_new(folder / "lab.json", result)}
        print(json.dumps(status))
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
