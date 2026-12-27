"""The host sees the followed route. Only the open public sheet can be downloaded."""
from pathlib import Path

from demo.refund_collection_view import downloadable
from demo.refund_consult_view import DECISIONS, REASONS, RESPONSES
from demo.refund_contrast_view import SHORT, STATE
from integrations.openjiuwen.inquiry import refund_contrast as contrast, refund_trial as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def render(doc, exchanges):
    views = {}
    for paper, _ in exchanges:
        for prompt in paper["questions"]:
            views.setdefault(trial.signature(prompt), contrast.visible(prompt["view"]))
    current, response = exchanges[-1]
    payload = {**doc, "pin": digest(doc), "views": views,
               "download": downloadable(canonical(current)) if response is None else None,
               "actions": SHORT, "states": STATE, "reasons": REASONS, "decisions": DECISIONS,
               "replies": RESPONSES}
    template = Path(__file__).with_name("refund_supplement.html").read_text(encoding="utf-8")
    need(template.count("__SUPPLEMENT__") == 1, "SUPPLEMENT_TEMPLATE")
    return template.replace("__SUPPLEMENT__", canonical(payload).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
