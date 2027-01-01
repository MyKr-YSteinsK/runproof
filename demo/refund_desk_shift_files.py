"""Verify the immutable input directory shared by shift review and single-file pickup."""
from collections.abc import Callable
from dataclasses import dataclass

from demo import refund_desk_recovery as recovery, refund_desk_rescue as rescue, refund_desk_retest as single
from demo import refund_desk_review as group, refund_desk_shift_view as view, refund_relay_files as files
from integrations.openjiuwen.inquiry import desk_rescue, desk_review, desk_shift as shift
from integrations.openjiuwen.inquiry.sources import canonical, need


def command(folder, pin):
    return recovery.WALK + "desk-shift --check " + recovery.identity((folder, pin))


def pages(inputs, interrupted, report):
    payload = rescue.materials(inputs)
    if interrupted:
        payload["rescue.json"] = canonical(interrupted)
    source = inputs.source or desk_review.compare(inputs.items)
    return {**payload, "report.json": canonical(report), "index.html": view.page(source, report)}


@dataclass(frozen=True)
class Batch:
    entries: list
    inputs: desk_rescue.Inputs
    report: dict
    payload: dict
    check: Callable[[], None]


def restore(folder, saved, progress, *, open_case=None):
    need(saved["schema"] == shift.SCHEMA, "SHIFT_SCHEMA")
    progress.pop("component", None)
    interrupted = None
    if saved["rescue_sha256"] is not None:
        progress["component"] = "rescue.json"
        raw = single.received((folder / "rescue.json", saved["rescue_sha256"]), desk_rescue.LIMIT)
        need(raw["schema"] == desk_rescue.SCHEMA, "RESCUE_SCHEMA")
        progress.pop("component")
        entries, inputs = rescue.restore(folder, raw, progress, open_case=open_case)
        progress["component"] = "rescue.json"
        interrupted = desk_rescue.verify(inputs, raw)
        progress.pop("component")
    else:
        progress["component"] = "report.json"
        pins = saved["inputs"]
        need(pins["a"] is pins["b"] is None and pins["review"] is not None, "SHIFT_INPUT")
        progress.pop("component")
        entries, inputs = rescue.restore(folder, saved, progress, open_case=open_case)
    progress["component"] = "report.json"
    report = shift.rebuild(inputs, interrupted, saved)
    progress.pop("component")
    payload = pages(inputs, interrupted, report)

    def check():
        group.exact(folder, entries, payload, progress)

    check()
    return Batch(entries, inputs, report, payload, check)


def load(pair, progress):
    group.checking(pair[0], progress)
    progress["component"] = "report.json"
    folder = files.directory(pair[0])
    return folder, single.received((folder / "report.json", pair[1]), shift.LIMIT)


def receive(pair, progress, *, open_case=None):
    folder, saved = load(pair, progress)
    return restore(folder, saved, progress, open_case=open_case)
