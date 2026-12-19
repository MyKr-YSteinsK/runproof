"""Recompute a three-paper exercise and locate suggestions without exposing the private card IDs."""

import argparse
from pathlib import Path

from . import blind_review as review, decision_handout as handout
from .answer_questions import Once
from .peer_risk import _decode_local, _reason
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


def positions(report, sheets, links):
    """Number from the distributed sheets, even if replies list answers in a different order."""
    questions = {}
    for paper, raw in sheets.items():
        for number, item in enumerate(_decode_local(raw)[0]["questions"], 1):
            questions[paper, item["id"]] = (number, item["operation"])

    rows = []
    for case, (_, original, renamed, hidden) in zip(report["cases"], links, strict=True):
        row = {**case, "operation": questions[original][1]}
        for field, slot in (("original", original), ("renamed", renamed), ("without_readback", hidden)):
            row[field] = {**case[field], "question": questions[slot][0]}
        rows.append(row)
    return report | {"schema": "runproof-paper-positions/v1", "status": "PAPER_POSITIONS_RECOMPUTED", "cases": rows}


def page(result):
    template = Path(__file__).with_name("paper_review.html").read_text(encoding="utf-8")
    data = canonical(result).decode("ascii").replace("<", "\\u003c")
    return template.replace("<!--positions-->", data).encode("utf-8")


def execute(args):
    common, sheets, links = review._papers(*args.cards)
    report, code = review._collect(common, sheets, links, args.reply, check=args.check)
    if code == 3:
        return report, code
    result = positions(report, sheets, links)
    if args.save_page is not None or args.check_page:
        receipt = handout.deliver(page(result), (), save=args.save_page, check=args.check_page, suffix=".html")
        result.pop("cases")
        result["page"] = receipt
    return result, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = ("FILE", "SHA256")
    parser.add_argument("--cards", nargs=2, metavar=pair, action=Once, required=True)
    parser.add_argument("--reply", action="append", nargs=3, metavar=("A|B|C", *pair), required=True)
    parser.add_argument("--check", nargs=2, metavar=pair, action=Once, required=True, help="saved blind review report")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--save-page", action=Once, metavar="NEW.html", help="write the host's private position guide")
    output.add_argument("--check-page", nargs=2, action=Once, metavar=pair, help="recompute a saved position guide")
    args = parser.parse_args(argv)
    try:
        result, code = execute(args)
    except (OSError, ValueError, RecursionError) as error:
        result, code = {"status": "REJECTED", "reason": _reason(error), "writes_authorized": False}, 3
    print(canonical(result).decode("ascii"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
