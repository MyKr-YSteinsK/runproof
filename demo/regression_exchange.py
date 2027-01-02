"""Blind file exchange for two external policies. Only the host holds the suite and both transcripts."""
import argparse
import json
from pathlib import Path
import sys
from secrets import token_hex

from demo.inquiry_practice import LIMIT, _fresh, _read, error_code
from integrations.openjiuwen.inquiry import change_agent, regression
from integrations.openjiuwen.inquiry.change_feedback import PROPOSALS, READS
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need

PRIVATE = "runproof.regression-private.v1"
PACKET = "runproof.regression-prompts.v1"
REPLY = "runproof.regression-replies.v1"
VERSIONS = {"left": "external-a", "right": "external-b"}


def _packet(cases, routes, session, side, turn):
    # A fresh session and a different permutation per lane. The public ID carries no suite index.
    pending = []
    for index, route in enumerate(routes[side]):
        if route and route[-1] in PROPOSALS:
            continue
        alias = digest([session, side, index])
        request, read = change_agent.observations(cases[index]["case"], index + 1)
        view = {"request": request | {"id": "C-" + alias[:32]},
                "observations": {name: read(name) for name in route}}
        pending.append((alias, index, view))
    if not pending:
        return None
    pending.sort()
    packet = {"schema": PACKET, "version": VERSIONS[side], "turn": turn,
              "round_id": digest([session, side, turn, routes]),
              "prompts": [view for _, _, view in pending]}
    return packet, [index for _, index, _ in pending]


def _apply(packet, indices, routes, reply):
    fields(reply, "schema", "packet_sha256", "replies")
    answers = reply["replies"]
    need(reply["schema"] == REPLY and reply["packet_sha256"] == digest(packet), "STALE_PACKET")
    need(type(answers) is list and len(answers) == len(indices), "REPLY_COUNT")
    for index, view, item in zip(indices, packet["prompts"], answers):
        fields(item, "input_sha256", "action")
        need(item["input_sha256"] == digest(view), "WRONG_PROMPT")
        action = item["action"]
        need(type(action) is str and action in READS + PROPOSALS and action not in routes[index],
             "INVALID_ACTION")
        routes[index].append(action)


def exchange(suite, state=None, replies=None):
    """Replay prior replies against their original packets. Never accept caller-supplied observations."""
    cases = regression.validate_suite(suite)["cases"]
    pin = digest(suite)
    if state is None:
        need(replies is None, "UNEXPECTED_REPLY")
        state = {"schema": PRIVATE, "suite_sha256": pin, "nonce": token_hex(32), "rounds": []}
    else:
        fields(state, "schema", "suite_sha256", "nonce", "rounds")
        need(state["schema"] == PRIVATE and state["suite_sha256"] == pin
             and type(state["nonce"]) is str and PIN.fullmatch(state["nonce"]), "SESSION")
        need(type(state["rounds"]) is list and len(state["rounds"]) < 4 and replies is not None, "TURN")
        state = state | {"rounds": [*state["rounds"], replies]}
    session = digest([pin, state["nonce"]])
    routes = {side: [[] for _ in cases] for side in VERSIONS}
    for turn in range(1, 6):  # up to three reads + proposal, then finalization
        pending = {}
        for side in VERSIONS:
            item = _packet(cases, routes, session, side, turn)
            if item:
                pending[side] = item
        if turn > len(state["rounds"]):
            if pending:
                return {"private.json": state, **{side + ".json": item[0] for side, item in pending.items()}}
            return {"report.json": regression.compare(suite, **VERSIONS, actions=routes)}
        need(pending, "AFTER_PROPOSAL")
        answers = state["rounds"][turn - 1]
        fields(answers, *pending)
        for side, (packet, indices) in pending.items():
            _apply(packet, indices, routes[side], answers[side])
    raise ValueError("TURN")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = dict(nargs=2, action=Once, metavar=("FILE", "SHA256"))
    cli.add_argument("--suite", required=True, **pair)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--start", action="store_true")
    mode.add_argument("--resume", **pair)
    for side in VERSIONS:
        cli.add_argument("--" + side, help="reply for " + VERSIONS[side], **pair)
    cli.add_argument("--out", type=Path, action=Once, required=True)
    args = cli.parse_args(argv)
    try:
        suite = _read(*args.suite)
        replies = {side: getattr(args, side) for side in VERSIONS if getattr(args, side)}
        need(bool(replies) == bool(args.resume), "RESUME_WITH_REPLIES")
        if args.start:
            files = exchange(suite)
        else:
            files = exchange(suite, _read(*args.resume), {side: _read(*ref) for side, ref in replies.items()})
        need(all(len(canonical(doc)) <= LIMIT for doc in files.values()), "SIZE")
        folder = _fresh(args.out)
        status = {"suite_sha256": digest(suite), "writes_authorized": False,
                  "files": {name: write_new(folder / name, doc) for name, doc in files.items()}}
        if "report.json" in files:
            status.update(passed=files["report.json"]["passed"])
        else:
            status.update(share_only={VERSIONS[s]: s + ".json" for s in VERSIONS if s + ".json" in files})
        print(json.dumps(status))
        return 2 if status.get("passed") is False else 0
    except (OSError, TypeError, ValueError, KeyError, OverflowError, RecursionError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
