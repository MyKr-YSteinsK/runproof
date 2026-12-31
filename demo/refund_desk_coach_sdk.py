"""Optional second opinion through the locked offline ReActAgent. No untrusted tool selection."""
from community.openjiuwen import review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_retest as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def run(python, folder, data, report, progress, checkpoints):
    """Dispatch only replayable tool calls. A missing archived read is not an SDK result."""
    routes, gaps = [], []
    for program in report["programs"]:
        for row in program["rows"]:
            branch = row["continuation"]
            if not branch:
                continue
            position = {"rule": program["rule"], "slots": row["slots"], "record_sha256": row["record_sha256"]}
            if branch["reason"] == "NO_RECORDED_READ":
                # A live desk read must deliver a new observation. Never fill the gap with a null.
                gaps.append(position)
            else:
                routes.append((position, branch))
    return dispatch(python, folder, data.items, data.check, report, progress, checkpoints, routes, gaps)


def dispatch(python, folder, items, check, report, progress, checkpoints, routes, gaps):
    """Replay only the checked, separate reviewer paths through the offline toolkit."""
    try:
        project = setup.layout(setup.ROOT)
    except OSError as exc:
        raise ValueError("SDK_LAYOUT_UNAVAILABLE") from exc
    need(python == project["python"], "USE_PINNED_PROJECT_SDK")
    if not routes:
        return {"bursts": 0, "calls": 0, "missing_reads": gaps}
    progress.update(stage="coach_sdk")
    audit = files.destination(folder.with_name(folder.name + ".react"), [])
    checkpoints.stage("正在核对本机 openJiuwen，将从停下的位置接手。",
                      "Checking local openJiuwen before resuming from the last stop.")
    refund_case.source.check_sdk(python)
    check()
    progress.update(stage="coach_sdk", records=str(audit))
    docs = {digest(item.record): item.record for item in items}
    traces = {}
    bursts = calls = 0
    with native.session(python, audit) as bridge:
        for index, (position, expected) in enumerate(routes, 1):
            slot = position["slots"][0]
            first = expected["steps"][0]["question"]
            checkpoints.stage(f"#{slot:02} · openJiuwen 复核第 {first['turn']} 步及后续。",
                              f"#{slot:02} · openJiuwen takes over at step {first['turn']}.")
            check()
            progress.update(slot=slot, turn=first["turn"], stage="coach_sdk")
            actual = coach.investigate(docs[position["record_sha256"]], first, bridge)
            need(canonical(dict(actual, from_sha256=expected["from_sha256"])) == canonical(expected),
                 "COACH_SDK_CHANGED")
            bursts += len(actual["bursts"])
            calls += len(actual["steps"])
            record = {**position, "report_sha256": digest(report), "continuation": actual}
            file = files.directory(audit) / f"route-{index:02}.json"
            traces[file] = canonical(record)
            io.write_new(file, traces[file])
            check()
            progress.update(slot=slot, turn=first["turn"], stage="coach_sdk")
    for file, raw in traces.items():
        need(files.read(file, trial.LIMIT) == raw, "COACH_SDK_CHANGED")
    progress.pop("turn", None)
    progress.pop("slot", None)
    return {"bursts": bursts, "calls": calls, "missing_reads": gaps, "audit": str(audit)}
