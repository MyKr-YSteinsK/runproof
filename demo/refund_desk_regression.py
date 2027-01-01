"""A portable retest of the original shortlist and every source record."""
from dataclasses import replace
from uuid import uuid4

from demo import refund_desk_coach as host, refund_desk_diagnosis as prior
from demo import refund_desk_lab_files as bundle, refund_desk_retest as single, refund_relay_files as files
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_diagnosis, desk_regression as regression
from integrations.openjiuwen.inquiry import desk_intervention as study
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def _render(data, sources, panel, candidate, report):
    from demo import refund_desk_regression_view as view

    pages = {"index.html": view.page(data, sources, panel, candidate, report)}
    if "intervention" in report:
        from demo import refund_desk_intervention_view as trace

        pages = {"comparison.html": pages["index.html"], "index.html": trace.page(data, candidate, report)}
    return {"report.json": canonical(report), "diagnosis.json": canonical(panel),
            **{prior.name(i): canonical(s) for i, s in enumerate(sources, 1)},
            "candidate.json": canonical(candidate), **pages}


def _result(folder, report, checked):
    pin = digest(report)
    return {"status": "REGRESSION_CHECKED" if checked else "REGRESSION_SAVED", "folder": str(folder),
            "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
            "check": host.command(folder, pin), "sdk_this_command": None, "provider_requests": 0,
            "new_refund_attempts": 0, "writes_authorized": False}


def _trial(data, sources, panel, number, nonce, rule, progress):
    lab, paper = host.original_lab(data, sources[0]["origin"])
    return panel, sources, number, nonce, data.source, data.items, lab, paper, rule, progress


def _ordinary(args, data, sources, panel, nonce, round_id, progress, checkpoints):
    if args.candidate:
        progress.update(stage="candidate", component="report.json")
        _, candidate, external = host.receive(args.candidate, progress)
        data = replace(data, guards=(data.check, external.check))
        respond = None
    else:
        origin = sources[0]["origin"]
        lab, paper = host.original_lab(data, origin)
        candidate, respond = host.collect(args, data, lab, paper, origin["answers"], round_id, progress, checkpoints)
    data.check()
    report = regression.build(panel, sources, args.program, candidate, nonce, data.source, data.items, progress,
                              respond=respond)
    if args.stdio:
        single.finish_stream(args.streams)
    return candidate, report, data


def save(args, folder, progress, checkpoints):
    original, saved = host._read(args.retest, progress)
    inputs = [original] + ([args.candidate[0]] if args.candidate else [])
    files.destination(folder, inputs)
    data, sources, panel = prior.verify(original, saved, progress)
    nonce = None if args.candidate else uuid4().hex
    round_id = regression.round_id(panel, args.program, nonce)
    dispatched = None
    if args.trace_context or args.workflow_python:
        inputs = _trial(data, sources, panel, args.program, nonce, args.rule, progress)
        if args.workflow_python:
            from demo import refund_desk_intervention as workflow

            candidate, report, data, dispatched = workflow.run(
                args.workflow_python, folder, data, progress, checkpoints, inputs)
        else:
            candidate, report = study.build(*inputs)
    else:
        candidate, report, data = _ordinary(args, data, sources, panel, nonce, round_id, progress, checkpoints)
    data.check()
    result = _result(folder, report, False)
    result["sdk_this_command"] = dispatched
    payload = _render(data, sources, panel, candidate, report)
    bundle.package(folder, data, payload, progress, checkpoints, result["check"])
    return result


def receive(folder, saved, progress):
    """Rebuild the old plan first. No external participant, extra read or SDK invocation."""
    progress.update(component="diagnosis.json")
    original = single.received((folder / "diagnosis.json", saved["diagnosis_sha256"]), desk_diagnosis.LIMIT)
    expected = ["diagnosis.json", "candidate.json", "report.json", "index.html"]
    if "intervention" in saved:
        expected.append("comparison.html")
    data, sources, panel = prior.rebuild(folder, original, progress, expected=expected)
    progress.update(stage="candidate", component="candidate.json")
    incoming = single.received((folder / "candidate.json", saved["candidate_sha256"]), coach.LIMIT)
    number, nonce = saved["program"], saved["nonce"]
    regression.check_candidate(sources, incoming, regression.round_id(panel, number, nonce))
    if "intervention" in saved:
        inputs = _trial(data, sources, panel, number, nonce, saved["intervention"]["rule"], progress)
        progress.update(stage="regression", component="report.json")
        candidate, report = study.build(*inputs, saved=saved)
        need(canonical(candidate) == canonical(incoming), "INTERVENTION_CANDIDATE")
    else:
        candidate = host.replay_checked(data, incoming, progress)
        progress.update(stage="regression", component="report.json")
        report = regression.build(panel, sources, number, candidate, nonce, data.source, data.items, progress, saved=saved)
    bundle.exact(folder, _render(data, sources, panel, candidate, report), progress)
    data.check()
    return _result(folder, report, True)
