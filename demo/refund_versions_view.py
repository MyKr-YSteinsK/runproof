"""Private offline comparison. Display only facts that had arrived before each choice."""
from pathlib import Path

from demo.refund_consult_view import DECISIONS, REASONS
from demo.refund_contrast_view import SHORT, STATE
from integrations.openjiuwen.inquiry.refund_versions import SIDES
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def render(report, sides, review=None):
    views, sheets = {}, {}
    for slot, side in zip(SIDES, sides, strict=True):
        sheets[slot] = side.evidence
        for key, facts in side.views.items():
            need(views.setdefault(key, facts) == facts, "VIEW_CHANGED")
        for row in report["rows"]:
            route = row[slot]
            if route:
                need(all(step["group"] in side.evidence for step in route["steps"]), "UNBOUND_STEP")
    data = {**report, "pin": digest(report), "views": views, "sheets": sheets,
            "actions": SHORT, "states": STATE, "decisions": DECISIONS, "reasons": REASONS}
    template = Path(__file__).with_name("refund_versions.html").read_text(encoding="utf-8")
    # Removing the optional slots must reproduce earlier comparisons byte for byte.
    slots = dict(PANEL="", FILTERS="", HINT="", DRAW="", BASE="", READY="")
    if review is not None:
        need(review["versions_sha256"] == data["pin"], "REVIEW_COMPARISON")
        data["returns"] = review
        data["review_pin"] = digest(review)
        panel = Path(__file__).with_name("refund_returns.html").read_text(encoding="utf-8")
        slots.update(PANEL="\n" + panel, FILTERS="\n  ...returnFilters(),",
                     HINT='\n  <p id="nextCheck"></p>', DRAW="\n showTask();",
                     BASE=".slice(returnTasks().length)", READY=";showReturns()")
    for key, value in slots.items():
        token = "__RETURN_" + key + "__"
        need(template.count(token) == 1, "COMPARISON_TEMPLATE")
        template = template.replace(token, value)
    need(template.count("__VERSIONS__") == 1, "COMPARISON_TEMPLATE")
    return template.replace("__VERSIONS__", canonical(data).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
