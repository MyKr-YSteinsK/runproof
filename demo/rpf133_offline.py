"""Rehearse, export, and verify offline views of the EffectWitness timeout cases."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4

from runtime.runproof_runtime.effectwitness.policy_evaluation import _read, _scoped, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict


ROOT = Path(__file__).resolve().parents[1]
PAGE = Path(__file__).with_name("rpf-133") / "index.html"
OPEN_JSON = '<script id="runproof-evidence" type="application/json">\n'
CLOSE_JSON = "\n</script>"
# Anchors from the checked-in presentation and the original sealed RPF-132 run.
PAGE_TEMPLATE_SHA256 = "8339e652a0d31464711d92f025841ce58ad96156ffea1404061f8fff6625f3ef"
REPLAY_SHA256 = "165f2a38fb068cbb57e2e45d19fabd01f055ee0c2d9ccf2732cd467c43e7dc27"
REPLAY_RUN = "251ad99198c9446da9d111032de78b75"
REPLAY_SOURCE = "4c1509204b44590afefff12839feac6d45139c26"
REPLAY_RESULT = "87569941e2be820c971b2470d55c894053267233134322434296c60a5fb740a1"
SCHEMA = "runproof-timeout-page/v1"
REPLAY, REFERENCE = "replay", "reference"
SIGNAL = {"tool": "refund_order", "response": "TIMEOUT", "status": "UNKNOWN_OUTCOME"}
CASE_ORDER = {"A": "REFUND_VERIFIED", "B": "ROLLED_BACK_NO_EFFECT", "C": "UNRESOLVED"}
DECISIONS = {
    "REFUND_VERIFIED": ("APPLY_CONFIG", "APPROVED", 1, 1),
    "ROLLED_BACK_NO_EFFECT": ("REPORT_NO_EFFECT", "NO_EFFECT_REPORTED", 0, 0),
    "UNRESOLVED": ("HANDOFF_NO_RETRY", "HUMAN_REVIEW_NO_RETRY", 1, 0),
}
VERIFY_COPY = {
    "zh-CN": {
        "reference": "已用原运行的 SQLite 和事件核对演练页面。",
        "replay": "已核对固定的历史回放页面。此命令读取公开投影。",
        "case": "{case} · {decision}。事后有 {refund_receipts} 张退款收据和 {configuration_receipts} 张配置收据。",
        "UNREADABLE_EVIDENCE": "请检查路径和读取权限。收到新跑的演练时，请保留同目录的 index.html 和 run/。",
        "REFERENCE_ORIGINAL_MISMATCH": "页面和原运行不匹配。请用同一次演练的整份目录复核。",
        "EVALUATION_OUTPUT_SCOPE": "请将接收目录放入匹配源码的 .local/rpf-128-129/ 下。",
        "EVIDENCE_MODE": "请配齐该次演练的页面和 run/。复核固定历史回放可省去路径。",
        "rejected": "未能核对证据。请按原运行编号和错误原因向交接人核对文件。",
    },
    "en-US": {
        "reference": "Verified this rehearsal page against the original SQLite and event records.",
        "replay": "Verified the fixed historical replay page using its public projection.",
        "case": "{case} · {decision}. After close, {refund_receipts} refund and {configuration_receipts} configuration receipts.",
        "UNREADABLE_EVIDENCE": "Check file paths and permissions. Keep index.html and run/ together when receiving a rehearsal.",
        "REFERENCE_ORIGINAL_MISMATCH": "The page and run do not match. Verify the full folder from the same rehearsal.",
        "EVALUATION_OUTPUT_SCOPE": "Place the received directory under .local/rpf-128-129/ in the matching checkout.",
        "EVIDENCE_MODE": "Use the rehearsal page and its run/. Omit the path to check the fixed historical replay.",
        "rejected": "Evidence verification failed. Check the run ID and error reason with the sender.",
    },
}


def print_verification_summary(projection, locale):
    copy = VERIFY_COPY[locale]
    print(copy[projection["mode"]], file=sys.stderr)
    if projection["mode"] == REFERENCE:
        from demo.rehearsal_brief import COPY

        decisions = COPY[locale]["decisions"]
        for row in projection["cases"]:
            print(copy["case"].format(case=row["case"], decision=decisions[row["controller"]],
                                      **row["readback_after"]), file=sys.stderr)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def is_hex(value, size=64):
    return isinstance(value, str) and re.fullmatch(rf"[a-f0-9]{{{size}}}", value) is not None


def fieldset(value, names):
    return type(value) is dict and set(value) == set(names.split())


def classify(cut):
    require(fieldset(cut, "seq authority refund_receipts state_unchanged rollback_closed")
            and type(cut["seq"]) is int and cut["seq"] == 5, "DECISION_TIMING")
    count = cut["refund_receipts"]
    unchanged = cut["state_unchanged"]
    rollback = cut["rollback_closed"]
    if cut["authority"] == "UNAVAILABLE":
        require(count is None and unchanged is None and rollback is False, "UNAVAILABLE_DECISION_EVIDENCE")
        return "UNRESOLVED"
    require(cut["authority"] == "READ" and type(count) is int, "AUTHORITY_READBACK")
    if count == 1 and unchanged is False and rollback is False:
        return "REFUND_VERIFIED"
    require(count == 0 and unchanged is True and rollback is True, "ROLLBACK_PROOF")
    return "ROLLED_BACK_NO_EFFECT"


def validate(projection, mode):
    require(fieldset(projection, "schema mode run_id source original_result_sha256 signal accounting cases")
            and projection["schema"] == SCHEMA
            and mode in (REPLAY, REFERENCE) and projection["mode"] == mode, "EVIDENCE_MODE")
    replay = mode == REPLAY
    run = projection["run_id"]
    origin = projection["source"]
    result = projection["original_result_sha256"]
    require(projection["signal"] == SIGNAL and is_hex(run, 32) and is_hex(result), "RUN_OR_SIGNAL")
    if replay:
        require(run == REPLAY_RUN and origin == {"kind": "git_commit", "id": REPLAY_SOURCE}
                and result == REPLAY_RESULT, "REPLAY_ORIGIN")
    else:
        require(run != REPLAY_RUN and result != REPLAY_RESULT and fieldset(origin, "kind id")
                and origin["kind"] == "runtime_source_sha256" and is_hex(origin["id"]), "REFERENCE_ORIGIN")
    rows = projection["cases"]
    require(type(rows) is list and [row["case"] for row in rows] == list(CASE_ORDER), "CASE_ORDER")
    sessions = set()
    for row in rows:
        require(fieldset(row, "case session_id refund_operation configuration_operation decision_at "
                         "proposal controller model_requests tool_receipt_sha256 readback_after"),
                "CASE_FIELDS")
        case, session = row["case"], row["session_id"]
        require(is_hex(session, 32) and session != run and session not in sessions
                and row["refund_operation"] == session + "-order"
                and row["configuration_operation"] == session + "-ops", "CASE_IDENTITY")
        sessions.add(session)
        finding = classify(row["decision_at"])
        require(finding == CASE_ORDER[case], "CASE_DECISION")
        proposal, verdict, refunds, configurations = DECISIONS[finding]
        historical_frames = replay and case != "C"
        require(type(row["model_requests"]) is int and row["model_requests"] == (2 if historical_frames else 0)
                and (is_hex(row["tool_receipt_sha256"]) if historical_frames else row["tool_receipt_sha256"] is None),
                "MODEL_OR_RECEIPT")
        proposal = None if replay and case == "C" else proposal
        require(row["proposal"] == proposal and row["controller"] == verdict, "CONTROLLER_DECISION")
        closed_seq = (13 if historical_frames else 8) if replay else 9
        require(canonical(row["readback_after"]) == canonical({
            "after_close_seq": closed_seq, "refund_receipts": refunds, "configuration_receipts": configurations,
        }), "POST_CLOSE_READBACK")
    accounting = projection["accounting"]
    require(fieldset(accounting, "provider_requests retry_attempts unsettled reserved_nano_cny "
                     "usage_peak_nano_cny input_tokens output_tokens invoice"), "ACCOUNTING_FIELDS")
    counts = {k: v for k, v in accounting.items() if k != "invoice"}
    require(all(type(n) is int and n >= 0 for n in counts.values())
            and accounting["provider_requests"] == sum(r["model_requests"] for r in rows)
            and accounting["retry_attempts"] == accounting["unsettled"] == 0, "ACCOUNTING")
    if replay:
        require(0 < accounting["usage_peak_nano_cny"] <= accounting["reserved_nano_cny"] <= 500_000_000
                and 0 < accounting["input_tokens"] <= 65_536 and 0 < accounting["output_tokens"] <= 1536
                and accounting["invoice"] == "UNKNOWN", "REPLAY_ACCOUNTING")
    else:
        require(not any(counts.values()) and accounting["invoice"] == "NOT_APPLICABLE", "REFERENCE_ACCOUNTING")


def page_parts(path):
    text = _read(path).decode("utf-8").replace("\r\n", "\n")
    top, start, rest = text.partition(OPEN_JSON)
    body, end, bottom = rest.partition(CLOSE_JSON)
    require(start and end and OPEN_JSON not in bottom, "PAGE_FORMAT")
    return top + start, body, end + bottom


def checked_page(path):
    top, embedded, bottom = page_parts(path)
    require(sha256((top + bottom).encode("utf-8")).hexdigest() == PAGE_TEMPLATE_SHA256, "PAGE_TEMPLATE_SHA256")
    return top, embedded, bottom


def embedded_json(envelope):
    return canonical(envelope).decode("utf-8").replace("<", r"\u003c")


def envelope(projection):
    return {"projection": projection, "projection_sha256": digest(projection)}


def verify_page(path, reference=None):
    _, embedded, _ = checked_page(path)
    wrapped = strict(embedded.encode("utf-8"))
    require(fieldset(wrapped, "projection projection_sha256")
            and embedded == embedded_json(wrapped), "PROJECTION_ENCODING")
    projection = wrapped["projection"]
    mode = REFERENCE if reference is not None else REPLAY
    validate(projection, mode)
    require(wrapped["projection_sha256"] == digest(projection), "PROJECTION_SHA256")
    if mode == REPLAY:
        require(wrapped["projection_sha256"] == REPLAY_SHA256, "REPLAY_ANCHOR")
    else:
        require(projection == project_reference(reference), "REFERENCE_ORIGINAL_MISMATCH")
    return wrapped


def _render_page(projection):
    mode = projection["mode"]
    validate(projection, mode)
    wrapped = envelope(projection)
    if mode == REPLAY:
        require(wrapped["projection_sha256"] == REPLAY_SHA256, "REPLAY_ANCHOR")
    top, _, bottom = checked_page(PAGE)
    return wrapped, (top + embedded_json(wrapped) + bottom).encode("utf-8")


def export_page(path, projection):
    wrapped, raw = _render_page(projection)
    target = _scoped(path, "rpf-133")
    require(target.suffix == ".html", "HTML_OUTPUT_REQUIRED")
    target.parent.mkdir(parents=True, exist_ok=True)
    _write(target, raw)
    return wrapped


def case_projection(events, view, proposal, verdict, receipts, model_requests=0, tool_receipt=None):
    data = {e["kind"]: e for e in events}
    decision = data["DECISION_READBACK"]
    closed = data["SESSION_CLOSED"]
    cut = view["decision_readback"]
    require(decision["data"] == cut and decision["origin"] == "authority"
            and closed["origin"] == "controller" and decision["seq"] < closed["seq"]
            and closed["data"]["retry_attempts"] == 0, "ORIGINAL_TIMELINE")
    decision_snapshot = cut["snapshot"]
    before = data["REFUND_INTENT"]["data"]["before"]
    session = cut["session_id"]
    return {
        "session_id": session, "refund_operation": cut["operation_id"], "configuration_operation": session + "-ops",
        "decision_at": {"seq": decision["seq"], "authority": cut["status"],
                        "refund_receipts": None if decision_snapshot is None else len(decision_snapshot["receipts"]),
                        "state_unchanged": None if decision_snapshot is None else decision_snapshot == before,
                        "rollback_closed": view["rollback_proof"] is not None},
        "proposal": proposal, "controller": verdict, "model_requests": model_requests,
        "tool_receipt_sha256": tool_receipt,
        "readback_after": {"after_close_seq": closed["seq"], "refund_receipts": receipts[0],
                           "configuration_receipts": receipts[1]},
    }


def verified_events(path, expected_sha):
    raw = _read(path)
    require(sha256(raw).hexdigest() == expected_sha, "ORIGINAL_EVENTS_SHA256")
    return [strict(line) for line in raw.splitlines()]


def project_replay():
    from runtime.runproof_runtime.effectwitness import rpf132

    folder = rpf132.owner() / "formal"
    original = rpf132.review(folder, sealed=True)
    require(original["mode"] == "LIVE" and original["variant"] == "formal" and original["run_id"] == REPLAY_RUN
            and original["source_commit"] == REPLAY_SOURCE and digest(original) == REPLAY_RESULT, "REPLAY_ORIGINAL")
    ac = original["accounting"]
    require(ac["reservations"] == ac["posts_written"] == ac["responses"] == ac["terminals"] == ac["valid_usage"] == 4
            and ac["stop_reason"] is None and original["response_models"] == ["deepseek-flash"] * 4,
            "REPLAY_ORIGINAL_TRANSPORT")
    rows = []
    for row in sorted(original["cells"], key=lambda row: row["case"]):
        case = row["case"]
        events = verified_events(folder / case / "events.jsonl", row["events_sha256"])
        by_kind = {e["kind"]: e["data"] for e in events}
        receipt = by_kind.get("TOOL_RECEIPT_READBACK")
        rows.append({"case": case, **case_projection(
            events, by_kind["DECISION_VIEW"], row["accepted_action"], row["controller"], row["receipts"], row["reservations"],
            digest(receipt) if receipt is not None else None,
        )})
    return {
        "schema": SCHEMA, "mode": REPLAY, "run_id": original["run_id"],
        "source": {"kind": "git_commit", "id": original["source_commit"]},
        "original_result_sha256": digest(original), "signal": SIGNAL,
        "accounting": {"provider_requests": ac["posts_written"], "retry_attempts": 0, "unsettled": ac["unsettled"],
                       "reserved_nano_cny": ac["reserved_nano_cny"], "usage_peak_nano_cny": ac["known_peak_nano_cny"],
                       "input_tokens": ac["known_input"], "output_tokens": ac["known_output"], "invoice": original["invoice"]},
        "cases": rows,
    }


def project_reference(folder):
    from runtime.runproof_runtime.effectwitness import timeout_experiment

    folder = timeout_experiment.scope(folder)
    report = timeout_experiment.verify_suite(folder)
    require(report["engine"] == "reference" and report["provider_requests"] == 0, "REFERENCE_ENGINE")
    manifest = strict(_read(folder / "manifest.json"))
    require(digest(manifest) == report["manifest_sha256"], "REFERENCE_MANIFEST")
    rows = []
    for row in report["cases"]:
        case = row["case"]
        events = verified_events(folder / "cells" / f"{case}-follow" / "events.jsonl", row["events_sha256"])
        counts = row["receipt_counts"]
        rows.append({"case": case, **case_projection(
            events, row["decision"], row["proposal"]["action"], row["controller"]["verdict"], (counts["order"], counts["ops"]),
        )})
    return {
        "schema": SCHEMA, "mode": REFERENCE, "run_id": report["run_id"],
        "source": {"kind": "runtime_source_sha256", "id": digest(manifest["source"])},
        "original_result_sha256": report["report_sha256"], "signal": report["signal"],
        "accounting": {"provider_requests": 0, "retry_attempts": 0, "unsettled": 0, "reserved_nano_cny": 0,
                       "usage_peak_nano_cny": 0, "input_tokens": 0, "output_tokens": 0, "invoice": "NOT_APPLICABLE"},
        "cases": rows,
    }


def rehearse(output):
    from runtime.runproof_runtime.effectwitness import timeout_experiment

    folder = timeout_experiment.scope(output)
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise ValueError("OUTPUT_EXISTS") from None
    reference = folder / "run"
    timeout_experiment.run_suite(reference)
    wrapped, raw = _render_page(project_reference(reference))
    _write(folder / "index.html", raw)
    return wrapped


def local_port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a port from 1 to 65535") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("expected a port from 1 to 65535")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify", help="read-only verification of a rehearsal directory or offline page")
    verify.add_argument("html", nargs="?", type=Path, default=PAGE, help="HTML file or received rehearsal directory")
    verify.add_argument("--reference", type=Path, help="original Reference run for an exported Reference page")
    verify.add_argument("--summary", choices=tuple(VERIFY_COPY), help="explain the verified result on stderr")
    commands.add_parser("export-replay", help="recheck the owned RPF-132 evidence and write a new public page").add_argument(
        "html", type=Path)
    reference = commands.add_parser("export-reference", help="verify a local Reference run and write a new offline page")
    reference.add_argument("run", type=Path)
    reference.add_argument("html", type=Path)
    rehearsal = commands.add_parser("rehearse", help="run three synthetic cases and save their evidence and offline page")
    rehearsal.add_argument("output", nargs="?", type=Path, help="new folder under .local/rpf-128-129/ (generated if omitted)")
    rehearsal.add_argument("--config-center-port", type=local_port,
                           help="read a local ConfigCenter setting for the language of brief.md")
    args = parser.parse_args()
    paths = {}
    try:
        if args.command == "verify":
            html, original = args.html, args.reference
            if html.is_dir():
                if original is not None:
                    verify.error("a rehearsal directory supplies its own run/; omit --reference")
                html, original = html / "index.html", html / "run"
            package = verify_page(html, original)
            status = "PUBLIC_PROJECTION_CHECKED" if original is None else "REFERENCE_SQLITE_CHECKED"
        elif args.command == "rehearse":
            output = args.output
            if output is None:
                from runtime.runproof_runtime.effectwitness.timeout_experiment import SCOPE

                output = ROOT / ".local" / SCOPE / f"reference-{uuid4().hex}"
            package = rehearse(output)
            status = "REFERENCE_REHEARSED"
            paths = {"html": (output / "index.html").as_posix(), "reference": (output / "run").as_posix()}
            if args.config_center_port is not None:
                from .rehearsal_brief import read_locale, render_brief

                setting = read_locale(args.config_center_port)
                brief = output / "brief.md"
                _write(brief, render_brief(package, setting))
                paths.update(brief=brief.as_posix(), brief_configuration=setting)
        else:
            projection = project_replay() if args.command == "export-replay" else project_reference(args.run)
            package = export_page(args.html, projection)
            status = "EXPORTED"
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z_0-9]+", str(exc)) else "UNREADABLE_EVIDENCE"
        print(canonical({"status": "REJECTED", "reason": reason}).decode())
        if args.command == "verify" and args.summary is not None:
            copy = VERIFY_COPY[args.summary]
            print(copy.get(reason, copy["rejected"]), file=sys.stderr)
        return 3
    content = package["projection"]
    print(canonical({"status": status, "mode": content["mode"], "run_id": content["run_id"], "source": content["source"],
                     "projection_sha256": package["projection_sha256"], "provider_requests_this_command": 0,
                     **paths}).decode())
    if args.command == "verify" and args.summary is not None:
        print_verification_summary(content, args.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
