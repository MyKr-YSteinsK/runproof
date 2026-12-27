"""Render the maintainer's private review. Only the question download goes to a participant."""
from pathlib import Path

from demo.refund_collection_view import downloadable
from demo.refund_consult_view import DECISIONS, REASONS, RESPONSES
from demo.refund_contrast_view import SHORT, STATE
from integrations.openjiuwen.inquiry import refund_contrast as contrast, refund_trial as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def render(report, paper, response):
    views = {}
    for number, prompt in enumerate(paper["questions"], 1):
        key = trial.signature(prompt)
        if key not in views:
            group = report["groups"][key]
            views[key] = {"visible": contrast.visible(prompt["view"]), "numbers": [],
                          **{k: group[k] for k in ("old", "disputed", "answers", "expected", "reached")}}
        views[key]["numbers"].append(number)
        if len(views[key]["answers"]) > 1:
            views[key].setdefault("by_number", []).append(response["answers"][number - 1]["action"])
    cases = []
    for entry in report["cases"]:
        cases.append({**{k: entry[k] for k in ("origin", "original", "candidate")},
                      "reference": entry["routes"][trial.REFERENCE]})
    payload = {**{k: report[k] for k in ("example", "every_step", "full", "sources", "summary",
                                         "questions_sha256", "replies_sha256")},
               "cases": cases, "groups": views, "pin": digest(report), "download": downloadable(canonical(paper)),
               "actions": SHORT, "states": STATE, "reasons": REASONS, "decisions": DECISIONS, "replies": RESPONSES}
    template = Path(__file__).with_name("refund_trial.html").read_text(encoding="utf-8")
    need(template.count("__TRIAL__") == 1, "TRIAL_TEMPLATE")
    return template.replace("__TRIAL__", canonical(payload).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
