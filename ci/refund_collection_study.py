"""One follow-up per case. Compare fixed and conditional requests, keeping availability identical."""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys

from community.openjiuwen import review_refunds as io
from demo import refund_question as cli, verify_refunds
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_collection as desk, refund_question as question
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, read_bytes
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

# The same responder holds one registration, one original ticket and one event file.
# T/E are the subject's bytes, t/e another turn, X an edited copy. One question buys one item.
# Name, registration, attachments, responder, next requested item, complete after it, unresolved attachment.
CASES = (
    ("both", "request", "TE", "correct", None, True, False),
    ("has-ticket", "event_pin", "T", "correct", "events", True, False),
    ("has-events", "ticket_pin", "E", "correct", "ticket", True, False),
    ("no-registration", "none", "ET", "correct", "registration", True, False),
    ("two-missing", "none", "E", "correct", "registration", False, False),
    ("no-file", "request", "", "correct", "ticket", False, False),
    ("mislabelled", "bad_kind", "TE", "correct", None, False, False),
    ("outside-batch", "unknown", "TE", "correct", None, False, False),
    ("two-targets", "conflict", "TE", "correct", None, False, False),
    ("duplicate", "request", "TT", "correct", "events", True, False),
    ("other-ticket", "event_pin", "tE", "correct", "ticket", True, True),
    ("other-events", "request", "eT", "correct", "events", True, True),
    ("wrong-reply", "ticket_pin", "T", "wrong", "events", False, True),
    ("no-reply", "request", "E", "absent", "ticket", False, False),
    ("edited", "request", "XT", "correct", "events", True, True),
    ("unknown-reply", "none", "ET", "unknown", "registration", False, False),
)

ARMS = ("registration", "ticket", "events", "direct", "guided")
DECISIONS = {"REFUND_VERIFIED": "confirmed", "UNRESOLVED": "hold", "ROLLED_BACK_NO_EFFECT": "rolled_back"}


def subjects(batch, last):
    """Compare equal-amount cases. The optional second trio must be disjoint."""
    turns = []
    for decision in DECISIONS:
        match = [c["turn"] for c in batch.review["cases"]
                 if c["finding_at_decision"] == decision and batch.requests[c["turn"]][2:] == ["CNY", 2500]]
        need(len(match) > int(last), "NEED_COMPLETE_TRIO")
        turns.append(match[-1] if last else match[0])
    return turns


def ask(role, response):
    """Same reply pool for every arm. A question may retrieve only the requested item."""
    if not role or response == "absent":
        return "", ""
    if role == "registration":
        return ("unknown" if response == "unknown" else "request"), ""
    item = {"ticket": "T", "events": "E"}[role]
    return "", item.lower() if response == "wrong" else item


def direct(key, files):
    # Control independent of tool output. Never use a file as a registration.
    if key == "none":
        return "registration"
    if key in ("bad_kind", "unknown", "conflict"):
        return None
    return "ticket" if "T" not in files else "events" if "E" not in files else None


def score(key, files, response, role):
    supplied, extra = ask(role, response)
    eligible = key in ("request", "ticket_pin", "event_pin") or key == "none" and supplied == "request"
    required = {"T", "E"}
    paired = eligible and required <= set(files + extra)
    unnecessary = (role == "registration" and key != "none" or role == "ticket" and "T" in files
                   or role == "events" and "E" in files)
    return {"questions": int(role is not None), "already_supplied": int(unnecessary), "complete": int(paired)}


def compare(session, directory, turns, *, last=False, bridge=None):
    totals = {name: dict.fromkeys(("questions", "already_supplied", "complete"), 0) for name in ARMS}
    results = []
    steps = {"inventory": 0, "inquiry": 0, "original_hold": 0, "complete_with_exclusions": 0}
    note = "Yesterday's CNY 25 handoff" if last else "昨天那笔 25 元退款"
    # Keep the evaluator and its answers out of the SDK.
    def collect(refs, pins, previous=None):
        def invoke(case):
            return native.run_session(bridge, case, collection=True)
        report = desk.collect(directory, note, refs, pins, previous=previous,
                              dispatch=invoke if bridge else None, investigate=bridge.run if bridge else None)
        steps["inventory"] += len(report["trace"])
        steps["inquiry"] += len(report["inquiry"])
        return report

    def files_for(n):
        packet = directory.packets[n]
        events = read_bytes(session / "turns" / f"{n:02d}" / "events.jsonl", 256 * 1024)
        need(sha256(events).hexdigest() == packet["entries"][0]["origin"]["events_sha256"], "EVENTS")
        return canonical(packet), events

    for idx, turn in enumerate(turns):
        other = turns[(idx + 1) % len(turns)]
        ticket, events = files_for(turn)
        wrong_ticket, wrong_events = files_for(other)
        subject = directory.packets[turn]["entries"][0]["source"]["request"]["id"]
        wrong = directory.packets[other]["entries"][0]["source"]["request"]["id"]
        material = {"T": ticket, "E": events, "t": wrong_ticket, "e": wrong_events, "X": ticket + b" "}
        pins = {letter: sha256(data).hexdigest() for letter, data in material.items()}
        keys = {"request": [subject], "ticket_pin": ["ticket:" + pins["T"]], "event_pin": ["events:" + pins["E"]],
                "bad_kind": ["ticket:" + pins["E"]], "conflict": [wrong, subject], "none": [],
                "unknown": [subject, "ticket:" + "a" * 64]}
        for name, key, files, response, planned, paired, excluded in CASES:
            refs = keys[key]
            supplied = [pins[k] for k in files]
            first = collect(refs, supplied)
            follow = first["next"]
            need(follow == planned == direct(key, files), "WRONG_QUESTION")
            reply, extra = ask(follow, response)
            final = first
            if reply or extra:
                final = collect(refs + keys.get(reply, []), supplied + [pins[k] for k in extra], first)
            need(final["complete"] is paired and bool(final["excluded"]) is excluded, "WRONG_PAIR")
            selected = final["check"]["selected"]
            valid = key not in ("bad_kind", "unknown", "conflict") and (key != "none" or reply == "request")
            need(bool(selected) == valid and not final["writes_authorized"], "SELECTION")
            if selected:
                decision = list(DECISIONS.values())[idx]
                need(selected["turn"] == turn and selected["decision"] == decision, "WRONG_DECISION")
                need(final["review"] == (not paired or excluded or decision == "hold"), "DISPOSITION")
                steps["original_hold"] += int(paired and decision == "hold")
            else:
                need(not final["matched"] and not final["trace"] and final["review"], "UNSUPPORTED_SELECTION")
            steps["complete_with_exclusions"] += int(paired and excluded)
            for arm in ARMS:
                # All arms stop when complete or blocked by invalid registration.
                which = follow if arm == "guided" else direct(key, files) if arm == "direct" else arm if planned else None
                metrics = score(key, files, response, which)
                if arm == "guided":
                    need(metrics["complete"] == final["complete"], "SCORE")
                for k, count in metrics.items():
                    totals[arm][k] += count
            results.append({"turn": turn, "case": name, "first": first, "reply": final if final is not first else None})
    return {"schema": "runproof-refund-collection-study/v1", "directory_sha256": directory.pin,
            "cases_sha256": digest(CASES), "last": last, "trials": results, "steps": steps, "totals": totals}


def main():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--session", action=io.Once, type=Path, required=True)
    parser.add_argument("--expect-manifest-sha256", action=io.Once, required=True)
    parser.add_argument("--last", action="store_true", help="use the last trio from a larger session")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", action=io.Once, type=Path)
    group.add_argument("--check", nargs=2, action=io.Once, metavar=("STUDY", "SHA256"))
    parser.add_argument("--sdk-python", action=io.Once, type=Path)
    args = parser.parse_args()
    need(not args.check or not args.sdk_python, "REPLAY_ONLY")
    pin = args.expect_manifest_sha256
    batch = cli.refund_origin.batch(args.session, pin)
    directory = question.Directory(cli.project(args.session, batch))
    turns = subjects(batch, args.last)
    out = args.out
    if out:
        out = _plain(out.absolute())
        need(not out.exists() and not out.resolve().is_relative_to(args.session.resolve()), "OUTPUT")
        out.mkdir(parents=True)
    with native.session(args.sdk_python, out / "framework") if args.sdk_python else nullcontext() as bridge:
        study = compare(args.session, directory, turns, last=args.last, bridge=bridge)
    verify_refunds.checked_files(args.session, pin)
    if out:
        io.write_new(out / "study.json", canonical(study))
    else:
        raw = read_bytes(_plain(Path(args.check[0]).absolute()), 512 * 1024)
        need(sha256(raw).hexdigest() == args.check[1] and canonical(study) == raw, "WRONG_STUDY")
    print(json.dumps({"trials": len(study["trials"]), "turns": turns, "steps": study["steps"], "totals": study["totals"],
                      "study_sha256": digest(study), "sdk_dispatched": bool(args.sdk_python),
                      "writes_authorized": False, "provider_requests": 0}))


if __name__ == "__main__":
    try:
        main()
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        print(f"Collection study stopped: {exc}", file=sys.stderr)
        raise SystemExit(3)
