"""Receive a full joint handoff or reproduce three controlled exercises for the same request."""
from contextlib import nullcontext

from community.openjiuwen import refund_combined as joint, refund_ledger as ledger, review_refunds as finance
from demo.refund_trace_view import render
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_trace as trace
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

need = ledger.need


def supplied_pins(args):
    pins = [getattr(args, "expect_" + key + "_sha256") for key in trace.ANCHORS]
    if getattr(args, "other_turn", None) is not None:
        need(not any(pin is not None for pin in pins), "UNEXPECTED_FINANCE_PINS")
        return None
    need(all(pin and ledger.PIN.fullmatch(pin) for pin in pins), "FINANCE_PINS_REQUIRED")
    return pins


def compare_copy(source, copy):
    """Compare only the files the verifier reproduced. No traversal of unexpected children."""
    finance.check_folder(_plain(source))
    need({f.name for f in source.iterdir()} == {f.name for f in copy.iterdir()}, "SOURCE_CHANGED")
    for expected in copy.iterdir():
        _plain(expected)
        path = source / expected.name
        if expected.is_dir():
            compare_copy(path, expected)
        else:
            need(finance.read(_plain(path), 1024 * 1024) == expected.read_bytes(), "SOURCE_CHANGED")


def exercise(selected, other, sdk, out):
    examples = trace.examples(selected, other)
    if sdk:
        out.mkdir(parents=True)
    with native.session(sdk, out / "framework") if sdk else nullcontext() as channel:
        return exercise_packets(examples, channel)


def exercise_packets(examples, channel=None):
    def invoke(case, *, supplement=False):
        return native.run_session(channel, case, supplement=supplement)

    packets = {}
    for name, (files, journal) in examples.items():
        left, right = joint.split(files, journal)
        result = left.extend(joint.prepare(left, right), invoke if channel else None)
        packets[name] = joint.Joint(left, right, result)
    return packets


def verify(args, selected):
    return verify_trace(args.folder, args.expect_trace_sha256, selected, args.other_turn, supplied_pins(args))


def verify_trace(folder, expected, selected, other, pins):
    need((other is None and pins and len(pins) == len(trace.ANCHORS))
         or (other is not None and pins is None), "TRACE_INPUTS")
    folder = _plain(folder.absolute())
    finance.check_folder(folder)
    labels = ("received",) if pins else trace.EXERCISE
    need({p.name for p in folder.iterdir()} == {"index.html", "trace.json", *labels}, "TRACE_FILES")
    raw = finance.read(_plain(folder / "trace.json"))
    need(ledger.digest(raw) == expected, "WRONG_TRACE")
    record = ledger.plugins.decode(raw)
    need(record.get("schema") == trace.SCHEMA, "TRACE_SCHEMA")
    packets = {}
    for name in labels:
        # In an exercise the session and control turn fix every original and each handoff.
        # A received handoff always requires four external anchors.
        anchors = pins or [record["records"][name]["anchors"][key] for key in trace.ANCHORS]
        packets[name] = joint.verified(_plain(folder / name), *anchors)
    check = trace.reconcile(selected, packets, other)
    need(ledger.encode(check) == raw, "TRACE_MISMATCH")
    need(render(check) == finance.read(_plain(folder / "index.html"), 1024 * 1024), "TRACE_PAGE")
    return folder, check


def create(args, selected, check_originals):
    out = _plain(args.out.absolute())
    need(not out.exists(), "OUTPUT_EXISTS")
    received = args.mode == "trace"
    sources = [args.session, args.joint] if received else [args.session]
    need(not any(out.resolve().is_relative_to(src.resolve()) for src in sources), "OUTPUT_INSIDE_INPUT")
    sdk = getattr(args, "sdk_python", None)
    other = getattr(args, "other_turn", None)
    if received:
        packets = {"received": joint.verified(_plain(args.joint.absolute()), *supplied_pins(args))}
    else:
        packets = exercise(selected, other, sdk, out)
    check = trace.reconcile(selected, packets, other)
    if not sdk:
        out.mkdir(parents=True)
    folder = out / "trace"

    def before_publish():
        if received:
            compare_copy(args.joint.absolute(), folder / "received")
        check_originals(args)

    save(folder, check, packets, before_publish)
    calls = [tool for packet in packets.values() for group in packet.report["checks"].values()
             for tool in group] if sdk else []
    return folder, check, calls


def save(folder, check, packets, before_publish):
    page = render(check)
    folder.mkdir()
    for name, packet in packets.items():
        packet.save(folder / name)
    before_publish()
    finance.write_new(folder / "index.html", page)
    finance.write_new(folder / "trace.json", ledger.encode(check))


def run(args, selected, check_originals):
    if args.mode == "verify-trace":
        folder, check = verify(args, selected)
        check_originals(args)
        calls = []
    else:
        folder, check, calls = create(args, selected, check_originals)
    result = {"status": "REVIEW_REQUIRED" if check["review"] else "CHECKED",
              "turn": check["decision"]["turn"], "finding_at_decision": check["decision"]["finding_at_decision"],
              "original_hold": check["original_hold"], "refund_retries": check["decision"]["refund_retries"],
              "records": check["records"], "folder": str(folder), "html": str(folder / "index.html"),
              "trace_sha256": ledger.digest(ledger.encode(check)), "sdk_calls": calls,
              "engine": native.ENGINE if calls else finance.PORTABLE, "provider_requests": 0, "writes_authorized": False}
    if args.ticket:
        result["ticket_sha256"] = args.ticket[1]
    if args.mode != "verify-trace":
        finance.write_new(args.out / "run.json", ledger.encode(result))
    return result
