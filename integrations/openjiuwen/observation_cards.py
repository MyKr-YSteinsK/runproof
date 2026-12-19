"""Turn a verified public RunProof exercise into neutral cards for blind_review.py."""

import argparse

from . import decision_handout as handout
from .answer_questions import Once
from .peer_risk import _reason
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


def observations(raw):
    data = handout.read_handout(raw, allow_refunds=True)
    cards = {}
    for row in data["questions"]:
        operation = row["task"] if data["schema"] == handout.SCHEMA else "refund"
        facts = row["facts"]
        if facts["readback"] == "unavailable":
            observation = "unavailable"
        elif facts.get("transaction") == "rolled_back":
            observation = "rolled_back"
        elif ((operation == "refund" and facts.get("matching_refund_receipts") == 1)
              or (operation == "save" and facts.get("receipt") == "matched" and facts.get("history_matches_intent"))):
            observation = "confirmed"
        else:
            raise ValueError("UNSUPPORTED_OBSERVATION")
        cards[row["id"]] = {"operation": operation, "observation": observation}
    return canonical(cards)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("questions")
    parser.add_argument("sha256")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save", action=Once)
    action.add_argument("--check", nargs=2, action=Once, metavar=("FILE", "SHA256"))
    args = parser.parse_args(argv)
    try:
        raw = handout.read_pinned(args.questions, args.sha256)
        result = handout.deliver(observations(raw), (), save=args.save, check=args.check)
    except (OSError, ValueError, RecursionError) as error:
        result = {"status": "REJECTED", "reason": _reason(error)}
    print(canonical(result | {"writes_authorized": False}).decode("ascii"))
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
