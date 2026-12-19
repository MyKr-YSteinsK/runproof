"""Find changed suggestions across two complete, independently pinned rounds of one exercise."""

import argparse
import sys
from pathlib import Path

from . import blind_review, decision_handout as handout, paper_round, review_papers
from .answer_questions import Once
from .peer_risk import _reason
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


VIEWS = ("original", "renamed", "without_readback")
FINDINGS = ("NEW_RISK", "RESOLVED", "CHANGED_RISK", "SAME_RISK", "CLEAR")


def checked_round(context, source):
    files = paper_round.open_round(source, context[0]["cards_sha256"])
    return review_round(context, files, source[1])


def review_round(context, files, pin):
    common, sheets, links = context
    report, code = paper_round.recheck(common, sheets, links, files)
    if code == 3:
        raise ValueError("INVALID_ROUND_REPLY")
    return review_papers.positions(report, sheets, links) | {"round_sha256": pin}


def transition(left, right):
    """Track a retry per question, even when it moves between two views of one case."""
    result = {key: left[key] for key in ("position", "operation", "observation", "withdrawn")}
    added, removed = [], []
    changed = False
    for name in VIEWS:
        old, new = left[name]["action"], right[name]["action"]
        result[name] = {"paper": left[name]["paper"], "question": left[name]["question"], "before": old, "after": new}
        if old != new:
            changed = True
            if old == "retry":
                removed.append(name)
            if new == "retry":
                added.append(name)
    if not left["flags"]:
        kind = "NEW_RISK" if right["flags"] else "CLEAR"
    elif not right["flags"]:
        kind = "RESOLVED"
    else:
        kind = "CHANGED_RISK" if changed else "SAME_RISK"
    return result | {"change": kind, "before_flags": left["flags"], "after_flags": right["flags"],
                     "retry_added": added, "retry_removed": removed}


def summarize(rows):
    by_change = {k.lower(): sum(row["change"] == k for row in rows) for k in FINDINGS}
    return {
        **by_change, "cases": len(rows), "withdrawn": sum(row["withdrawn"] for row in rows),
        "before_risks": sum(bool(row["before_flags"]) for row in rows),
        "after_risks": sum(bool(row["after_flags"]) for row in rows),
        "retry_added": sum(bool(row["retry_added"]) for row in rows),
        "retry_removed": sum(bool(row["retry_removed"]) for row in rows),
    }


def compare(cards, before, after):
    context = blind_review._papers(*cards)
    first = checked_round(context, before)
    last = first if before == after else checked_round(context, after)
    return describe(cards[1], first, last)


def describe(cards_pin, first, last):
    # Positions and view assignments come from the same master, never the reply object order.
    rows = [transition(left, right) for left, right in zip(first["cases"], last["cases"], strict=True)]
    groups = {}
    for op in blind_review.OPERATIONS:
        selected = [row for row in rows if row["operation"] == op]
        if selected:
            groups[op] = summarize(selected)
    keys = ("round_sha256", "report_sha256", "reply_sha256", "assessment", "counts")
    return {
        "schema": "runproof-paper-comparison/v1", "status": "PAPER_ROUNDS_COMPARED",
        "cards_sha256": cards_pin, "order": "AS_SUPPLIED",
        "before": {key: first[key] for key in keys}, "after": {key: last[key] for key in keys},
        "same_reply_bytes": first["reply_sha256"] == last["reply_sha256"],
        "same_choices": all(row[k]["before"] == row[k]["after"] for row in rows for k in VIEWS),
        "counts": summarize(rows), "operations": groups, "cases": rows, "writes_authorized": False,
        "issuer": "NOT_ESTABLISHED", "independent_reviewers": "NOT_ESTABLISHED",
    }


def exit_code(result):
    return 0 if all(result[k]["assessment"] == "CONSISTENT" for k in ("before", "after")) else 2


def explain(data, locale):
    zh = locale == "zh-CN"
    counts = data["counts"]
    def say(cn, en):
        print(cn if zh else en, file=sys.stderr)

    say(f"按提供顺序对照 {counts['cases']} 笔。新增风险 {counts['new_risk']}，修正 {counts['resolved']}。",
        f"{counts['cases']} cases in the supplied order. New risks {counts['new_risk']}, resolved {counts['resolved']}.")
    if not counts["withdrawn"]:
        say("原本均无读回，不能判断撤去证据的影响。", "No readbacks could be removed. The withdrawal test is inconclusive.")
    if data["same_choices"]:
        say("三卷选择完全相同。", "All choices match across rounds.")
    operations = dict(refund="退款", save="保存", shipment="发货", notification="通知", other="其他写入")
    names = dict(NEW_RISK="新增风险", RESOLVED="已修正", CHANGED_RISK="仍有风险，建议有变",
                 SAME_RISK="仍有相同风险", CLEAR="无异常")
    for row in sorted(data["cases"], key=lambda r: not r["retry_added"]):
        if row["change"] == "CLEAR":
            continue
        op = row["operation"]
        parts = [f"#{row['position']}", operations[op] if zh else op, names[row["change"]] if zh else row["change"]]
        for key, cn, en in (("retry_added", "新增重试提议", "retry added"), ("retry_removed", "撤回重试提议", "retry removed")):
            if row[key]:
                slots = ", ".join(row[v]["paper"] + str(row[v]["question"]) for v in row[key])
                parts.append((cn if zh else en) + " " + slots)
        print(" · ".join(parts), file=sys.stderr)
    say("只核对练习建议。未执行或批准重试。", "Exercise advice only. No retry was made or authorized.")


def page(result):
    template = Path(__file__).with_name("paper_changes.html").read_text(encoding="utf-8")
    if template.count("<!--comparison-->") != 1:
        raise ValueError("COMPARISON_TEMPLATE")
    data = canonical(result).decode("ascii").replace("<", "\\u003c")
    return template.replace("<!--comparison-->", data).encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = ("FILE", "SHA256")
    for flag in ("--cards", "--before", "--after"):
        parser.add_argument(flag, action=Once, nargs=2, metavar=pair, required=True)
    parser.add_argument("--summary", action=Once, choices=("zh-CN", "en-US"))
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--save", action=Once, metavar="NEW.json")
    output.add_argument("--check", action=Once, nargs=2, metavar=pair)
    output.add_argument("--save-page", action=Once, metavar="NEW.html", help="write a private offline comparison")
    output.add_argument("--check-page", action=Once, nargs=2, metavar=pair)
    args = parser.parse_args(argv)
    try:
        result = compare(args.cards, args.before, args.after)
        if args.save is not None or args.check:
            receipt = handout.deliver(canonical(result), (), save=args.save, check=args.check)
            result = result | {"comparison": receipt}
        elif args.save_page is not None or args.check_page:
            receipt = handout.deliver(page(result), (), save=args.save_page, check=args.check_page, suffix=".html")
            result = result | {"page": receipt}
        if args.summary:
            explain(result, args.summary)
        if "comparison" in result or "page" in result:
            result.pop("cases")
        code = exit_code(result)
    except (OSError, ValueError, RecursionError) as error:
        result, code = {"status": "REJECTED", "reason": _reason(error), "writes_authorized": False}, 3
    print(canonical(result).decode("ascii"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
