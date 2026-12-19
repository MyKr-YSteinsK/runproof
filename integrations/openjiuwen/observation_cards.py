"""Turn a verified exercise into neutral cards or render one offline paper from pinned cards."""

import argparse

from . import blind_review, decision_handout as handout
from .answer_questions import Once, _render_sheet
from .peer_risk import _decode_local, _reason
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
    parser.add_argument("source", help="public questions JSON, or the exercise cards JSON with --paper")
    parser.add_argument("sha256")
    parser.add_argument("--paper", choices=tuple(blind_review.PAPERS), action=Once,
                        help="write or verify just this reviewer's standalone HTML page")
    parser.add_argument("--drafts", action="store_true", help="allow local progress files on this paper only")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save", action=Once)
    action.add_argument("--check", nargs=2, action=Once, metavar=("FILE", "SHA256"))
    args = parser.parse_args(argv)
    if args.drafts and not args.paper:
        parser.error("--drafts requires --paper")
    try:
        raw = handout.read_pinned(args.source, args.sha256)
        if args.paper:
            # Derive the exact same single public paper as the independent comparator.
            papers, _ = blind_review._arrange(_decode_local(raw)[0], args.sha256)
            paper = papers[args.paper]
            result = handout.deliver(_render_sheet(paper, "blind", drafts=args.drafts), (),
                                     save=args.save, check=args.check,
                                     suffix=".html")
            result.update(paper=args.paper, sheet_sha256=blind_review._digest(paper))
        else:
            result = handout.deliver(observations(raw), (), save=args.save, check=args.check)
    except (OSError, ValueError, RecursionError) as error:
        result = {"status": "REJECTED", "reason": _reason(error)}
    print(canonical(result | {"writes_authorized": False}).decode("ascii"))
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
