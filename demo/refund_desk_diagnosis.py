"""Build a portable diagnosis from completed replays. No contact with a participant or SDK."""
from dataclasses import replace

from demo import refund_desk_coach as host, refund_desk_diagnosis_view as view
from demo import refund_desk_lab_files as bundle, refund_desk_retest as single, refund_relay_files as files
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_diagnosis as diagnosis
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def name(index):
    return f"source-{index:02}.json"


def render(data, sources, report):
    return {"report.json": canonical(report), **{name(i): canonical(source) for i, source in enumerate(sources, 1)},
            "index.html": view.page(data, sources, report)}


def _result(folder, report, checked):
    pin = digest(report)
    return {"status": "DIAGNOSIS_CHECKED" if checked else "DIAGNOSIS_SAVED", "folder": str(folder),
            "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
            "check": host.command(folder, pin), "sdk_this_command": None, "provider_requests": 0,
            "new_refund_attempts": 0, "writes_authorized": False}


def _input(progress, number):
    for key in ("slot", "turn", "side", "component"):
        progress.pop(key, None)
    if number is None:
        progress.pop("source", None)
    else:
        progress.update(source=number, component="report.json")


def save(pairs, folder, progress, checkpoints):
    need(1 <= len(pairs) <= diagnosis.MAX_PROGRAMS, "DIAGNOSIS_COUNT")
    files.destination(folder, [pair[0] for pair in pairs])
    sources, guards = [], []
    for i, pair in enumerate(pairs, 1):
        _input(progress, i)
        _, source, data = host.receive(pair, progress)
        if len(pairs) > 1:
            need(len(source["programs"]) == 1, "DIAGNOSIS_COUNT")
        if sources:
            need(canonical(sources[0]["origin"]) == canonical(source["origin"]), "COACH_DIFFERENT_LAB")
            need(all(s["round"] != source["round"] for s in sources), "COACH_DUPLICATE")
        else:
            common = data
        sources.append(source)
        guards.append(data.check)
    _input(progress, None)

    def unchanged():
        for i, check in enumerate(guards, 1):
            _input(progress, i)
            check()
        _input(progress, None)

    report = diagnosis.build(sources)
    shared = replace(common, guards=(unchanged,))
    result = _result(folder, report, False)
    bundle.package(folder, shared, render(shared, sources, report), progress, checkpoints, result["check"])
    return result


def rebuild(folder, saved, progress, *, expected=("report.json", "index.html")):
    """Recheck the shared lab, then each program, including isolated and skipped questions."""
    need(saved["schema"] == diagnosis.SCHEMA, "DIAGNOSIS_SCHEMA")
    pins = saved["sources"]
    need(type(pins) is list and 1 <= len(pins) <= diagnosis.MAX_PROGRAMS, "DIAGNOSIS_COUNT")
    expected = [*expected, *(name(i + 1) for i in range(len(pins)))]
    progress.pop("component", None)
    bundle.inventory(folder, expected, progress)
    sources = []
    for i, pin in enumerate(pins, 1):
        _input(progress, i)
        progress["component"] = name(i)
        original = single.received((folder / name(i), pin), coach.LIMIT)
        need(original["schema"] == coach.SCHEMA, "COACH_SCHEMA")
        if sources:
            need(canonical(original["origin"]) == canonical(sources[0]["origin"]), "COACH_DIFFERENT_LAB")
            source = host.replay_checked(data, original, progress)
        else:
            data, source = host.rebuild(folder, original, progress)
        if len(pins) > 1:
            need(len(source["programs"]) == 1, "DIAGNOSIS_COUNT")
        sources.append(source)
    _input(progress, None)
    progress.update(stage="diagnosis", component=expected[0])
    report = diagnosis.build(sources)
    need(canonical(saved) == canonical(report), "DIAGNOSIS_CHANGED")
    return data, sources, report


def verify(folder, saved, progress):
    data, sources, report = rebuild(folder, saved, progress)
    payload = render(data, sources, report)

    def guard():
        bundle.exact(folder, payload, progress)
        data.check()

    guard()
    return replace(data, guards=(guard,)), sources, report


def receive(folder, saved, progress):
    _, _, report = verify(folder, saved, progress)
    return _result(folder, report, True)
