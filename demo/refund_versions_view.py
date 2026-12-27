"""Private offline comparison. Display only facts that had arrived before each choice."""
from pathlib import Path

from demo.refund_consult_view import DECISIONS, REASONS
from demo.refund_contrast_view import SHORT, STATE
from integrations.openjiuwen.inquiry.refund_versions import SIDES
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def render(report, sides):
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
    need(template.count("__VERSIONS__") == 1, "COMPARISON_TEMPLATE")
    return template.replace("__VERSIONS__", canonical(data).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
