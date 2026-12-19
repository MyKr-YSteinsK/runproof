"""Recompute a three-paper exercise and locate suggestions without exposing the private card IDs."""

import argparse
import sys
from pathlib import Path

from . import blind_review as review, decision_handout as handout, paper_round
from .answer_questions import Once
from .peer_risk import _decode_local, _load_pinned, _reason
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


def _inspect(sheet, pins, path, digest):
    """Diagnose structure only after checking the original file and its assigned paper."""
    try:
        value, _ = _load_pinned(path, digest)
    except (OSError, ValueError, RecursionError) as error:
        return {"reason": _reason(error)}
    if digest in pins.values():
        return {"reason": "QUESTION_FILE"}
    if not isinstance(value, dict) or set(value) != {"sheet_sha256", "answers"}:
        return {"reason": "REPLY_FORMAT"}
    try:
        review._answers(sheet, value)
    except ValueError as error:
        if str(error) == "SHEET_MISMATCH":
            paper = next((p for p, pin in pins.items() if pin == value["sheet_sha256"]), None)
            return {"reason": "WRONG_PAPER", "matches": paper} if paper else {"reason": "UNKNOWN_SHEET"}
        choices = value["answers"]
        if not isinstance(choices, dict):
            return {"reason": "REPLY_FORMAT"}
        rows = _decode_local(sheet)[0]["questions"]
        order = {row["id"]: i for i, row in enumerate(rows, 1)}
        return {
            "reason": "CHECK_ANSWERS",
            "missing": [i for key, i in order.items() if key not in choices],
            "invalid": [i for key, i in order.items() if key in choices and choices[key] not in tuple(review.ACTIONS)],
            "extra_count": len(choices.keys() - order.keys()),
        }
    return {"reason": "COMPLETE"}


def intake(sheets, pins, replies):
    if len(replies) > 3 or any(name not in sheets for name, *_ in replies):
        raise ValueError("EXPECTED_UP_TO_THREE_PAPERS")
    papers = {}
    for name, sheet in sheets.items():
        selected = [pair for label, *pair in replies if label == name]
        if len(selected) != 1:
            papers[name] = {"reason": "DUPLICATE_PAPER" if selected else "MISSING_PAPER"}
        else:
            papers[name] = _inspect(sheet, pins, *selected[0])
    needs = [name for name, item in papers.items() if item["reason"] != "COMPLETE"]
    return {
        "schema": "runproof-paper-intake/v1", "status": "INCOMPLETE" if needs else "READY_FOR_REVIEW",
        "papers": papers, "needs_attention": needs, "scored": False, "writes_authorized": False,
    }, 3 if needs else 0


def explain_intake(result, locale):
    zh = locale == "zh-CN"
    labels = {
        "COMPLETE": ("已收齐，可保留原件", "Complete. Keep this original."),
        "MISSING_PAPER": ("未收到，需补交", "Missing. Request this reply."),
        "DUPLICATE_PAPER": ("卷号重复，核实应保留哪一份", "Repeated label. Check which reply to keep."),
        "WRONG_PAPER": ("题面指纹对应另一卷，请核对来源", "Sheet digest matches another paper. Check its source."),
        "QUESTION_FILE": ("这是题面，请索取答卷", "Question file. Request the reply."),
        "UNKNOWN_SHEET": ("题面指纹不属于本次练习", "Sheet digest outside this exercise."),
        "REPLY_FORMAT": ("请按原卷格式重新交卷", "Request a reply in the original format."),
        "CHECK_ANSWERS": ("按卷内题号检查", "Check question numbers on this paper."),
        "DIGEST_MISMATCH": ("答卷与独立指纹不符", "Reply digest mismatch."),
        "DIGEST_FORMAT": ("核实答卷指纹格式", "Check the reply digest format."),
        "DUPLICATE_KEY": ("文件有重复字段", "Duplicate JSON key."),
    }
    for name, item in result["papers"].items():
        reason = item["reason"]
        note = labels.get(reason, ("请核实答卷原件", "Check the original reply."))[not zh]
        if "matches" in item:
            note += " · " + item["matches"]
        for key, label in (("missing", "漏答" if zh else "Missing"), ("invalid", "无效" if zh else "Invalid")):
            if item.get(key):
                note += " · " + label + " " + ", ".join(map(str, item[key]))
        if item.get("extra_count"):
            note += (" · 多余编号数 " if zh else " · Extra IDs ") + str(item["extra_count"])
        print(name, note, file=sys.stderr)
    print("仅检查收件，未评分，未授权写入。" if zh else "Intake only. No scoring or write permission.", file=sys.stderr)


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
    if args.intake:
        return intake(sheets, common["sheet_sha256"], args.reply or [])
    if args.round or args.save_round is not None:
        files = (paper_round.open_round(args.round, common["cards_sha256"]) if args.round
                 else paper_round.collect(args.reply, args.check))
        report, code = paper_round.recheck(common, sheets, links, files)
    else:
        report, code = review._collect(common, sheets, links, args.reply, check=args.check)
    if code == 3:
        return report, code
    if args.replace_reply:
        files, change = paper_round.replace_reply(common, sheets, links, files, args.replace_reply)
        change.update(previous_round_sha256=args.round[1], previous_assessment=report["assessment"])
        report, code = paper_round.recheck(common, sheets, links, files)
        if code == 3:
            return report, code
        report["replacement"] = change
    result = positions(report, sheets, links)
    if args.save_round is not None or args.check_replacement:
        result.pop("cases")
        result["round"] = handout.deliver(paper_round.encode(files, common["cards_sha256"]), (),
                                          save=args.save_round, check=args.check_replacement, limit=paper_round.LIMIT)
    elif args.restore is not None:
        result.pop("cases")
        result["restored"] = paper_round.restore(files, args.restore)
    elif args.save_page is not None or args.check_page:
        receipt = handout.deliver(page(result), (), save=args.save_page, check=args.check_page, suffix=".html")
        result.pop("cases")
        result["page"] = receipt
    return result, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = ("FILE", "SHA256")
    parser.add_argument("--cards", nargs=2, metavar=pair, action=Once, required=True)
    parser.add_argument("--reply", action="append", nargs=3, metavar=("A|B|C", *pair))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", nargs=2, metavar=pair, action=Once, help="saved blind review report")
    mode.add_argument("--round", nargs=2, metavar=pair, action=Once, help="verify one saved round against the master")
    mode.add_argument("--intake", action="store_true", help="identify missing or invalid replies without scoring")
    parser.add_argument("--explain", action=Once, choices=("zh-CN", "en-US"), help="explain intake on stderr")
    parser.add_argument("--replace-reply", nargs=3, action=Once, metavar=("A|B|C", *pair),
                        help="recompute a verified round with one new reply")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--check-replacement", action=Once, nargs=2, metavar=pair,
                        help="rebuild a replacement round and check its exact bytes")
    output.add_argument("--save-page", action=Once, metavar="NEW.html", help="write the host's private position guide")
    output.add_argument("--check-page", nargs=2, action=Once, metavar=pair, help="recompute a saved position guide")
    output.add_argument("--save-round", action=Once, metavar="NEW.json", help="save the three checked replies and report")
    output.add_argument("--restore", action=Once, metavar="NEW_DIR", help="restore all four originals in a new directory")
    args = parser.parse_args(argv)
    if args.round and (args.reply or args.explain):
        parser.error("--round cannot be combined with individual replies or --explain")
    if args.replace_reply and not (args.round and (args.save_round is not None or args.check_replacement)):
        parser.error("--replace-reply requires --round and either --save-round or --check-replacement")
    if args.check_replacement and not args.replace_reply:
        parser.error("--check-replacement requires --replace-reply")
    if args.save_round is not None and not (args.check or args.replace_reply):
        parser.error("--save-round requires --check or a single replacement")
    if args.restore is not None and not args.round:
        parser.error("--restore requires --round")
    if args.intake and (args.save_page is not None or args.check_page):
        parser.error("--intake cannot create or check a result page")
    if args.check and (not args.reply or args.explain):
        parser.error("--check requires replies and cannot be used with --explain")
    try:
        result, code = execute(args)
    except (OSError, ValueError, RecursionError) as error:
        result, code = {"status": "REJECTED", "reason": _reason(error), "writes_authorized": False}, 3
    if args.explain and "papers" in result:
        explain_intake(result, args.explain)
    print(canonical(result).decode("ascii"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
