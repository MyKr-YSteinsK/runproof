"""Host boundary for an optional, pinned openJiuwen workflow per public question."""
from contextlib import ExitStack
from dataclasses import replace

from community.openjiuwen import review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_intervention as study, refund_context
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def preview(record, request, handoff_sha256, *, swap=None):
    result = study.paired(record, handoff_sha256, swap)
    raw = canonical(result)
    need(len(raw) <= 256 * 1024, "DUEL_PREVIEW_LIMIT")
    return {"duel": raw.decode(), "sha256": digest(result)}


def run(python, folder, data, progress, checkpoints, arguments):
    """Open a single audited worker lazily. Even a fully unlocated roster must not trigger a call."""
    need(python == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    audit = files.destination(folder.with_name(folder.name + ".workflows"), [])
    traces, bridge = {}, None

    def ask(packet, rule, number, role):
        nonlocal bridge
        need(number == len(traces) + 1 and number <= study.MAX_CALLS, "INTERVENTION_SEQUENCE")
        frame = {"op": "refund_context", "rule": rule, "packet": packet}
        need(len(canonical(frame)) < 16384, "SDK_FRAME")
        position = {key: progress[key] for key in ("slot", "turn")}
        if bridge is None:
            progress.update(stage="retest_sdk")
            checkpoints.stage("正在核对本机 openJiuwen 与依赖。", "Checking the pinned local openJiuwen environment.")
            refund_case.source.check_sdk(python)
            data.check()
            progress["records"] = str(audit)
            bridge = stack.enter_context(native.session(python, audit))
        if number == 1 or number % 10 == 0 or role == "RESUMED":
            checkpoints.stage(f"openJiuwen 第 {number} 次作答 · #{position['slot']:02} 第 {position['turn']} 步。",
                              f"openJiuwen call {number} · #{position['slot']:02}, step {position['turn']}.")
        data.check()
        progress.update(position, stage="retest_sdk")
        bridge.send(frame)
        reply = bridge.get()
        data.check()
        progress.update(position, stage="retest_sdk")
        refund_context.check(packet, reply)
        trace = canonical({"number": number, "kind": role, "request": frame, "result": reply})
        path = files.directory(audit) / f"call-{number:03}.json"
        io.write_new(path, trace)
        traces[path] = trace
        return reply

    with ExitStack() as stack:
        candidate, report = study.build(*arguments, dispatch=ask)
    experiment = report["intervention"]
    need(experiment["counts"]["calls"] == len(traces), "INTERVENTION_SEQUENCE")
    receipt = {"engine": experiment["engine"], "started": bridge is not None, "calls": len(traces)}
    if bridge is None:
        return candidate, report, data, receipt
    index = canonical({"report_sha256": digest(report), "calls": experiment["calls"]})
    marker = files.directory(audit) / "calls.json"
    io.write_new(marker, index)
    traces[marker] = index
    # native.session checked the boundary on worker exit. Freeze it with the numbered calls
    # through the last package read, including the set of dispatch receipts.
    boundary = audit / "sdk" / "audit.json"
    traces[boundary] = files.read(boundary, 4096)
    calls = {f"call-{i:03}.json" for i in range(1, len(experiment["calls"]) + 1)}

    def unchanged():
        names = (p.name for p in files.directory(audit).iterdir())
        need({n for n in names if n.lower().startswith("call-")} == calls, "INTERVENTION_AUDIT_CHANGED")
        for path, original in traces.items():
            need(files.read(path, len(original)) == original, "INTERVENTION_AUDIT_CHANGED")

    receipt.update(version=experiment["version"], roles=experiment["counts"]["roles"], audit=str(audit))
    return candidate, report, replace(data, guards=(*data.guards, unchanged)), receipt
