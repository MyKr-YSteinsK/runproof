"""Practice and audit refund and configuration readbacks across two saved selections."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent_investigation import summarize
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import _amount, _execution_snapshot
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict

from . import config_trace, receipt_trace, review_sessions, session_exam, session_practice, session_suite
from .batch_report import read_report, save_report
from .session_folder import index_files, new_directory, save_file
from .session_resend import separate


RECEIPT_CASES = ("export", "repeat", "conflict", "multi", "wrong", "different", "missing", "blank", "status", "absent")
CONFIG_CASES = ("changed", "revision", "receipt", "absent", "unreadable")
COMBINED = "runproof.session-readback-audit/v1"


def _config_variant(clean, kind):
    report = strict(clean)
    reading = report["readings"][1]
    state = reading["snapshot"]
    if state["config"]["release"] != "release-v2" or state["config"]["revision"] != 1 or len(state["receipts"]) != 1:
        raise ValueError("UNEXPECTED_PRACTICE_CONFIG")
    if kind == "changed":
        state["config"].update(release="release-v3", revision=2)
    elif kind == "revision":
        state["config"]["revision"] = 2
    elif kind == "receipt":
        state["receipts"][0].update(release="release-v1", revision=0)
    elif kind == "absent":
        state["receipts"].clear()
    elif kind == "unreadable":
        reading.update(error="TARGET_UNREADABLE", snapshot=None)
    else:
        raise ValueError("UNKNOWN_CONFIG_CASE")
    return _resummarize(report)


def _variant(clean, kind="simulated"):
    # Only the freshly generated synthetic observation is varied. Keep session and Witness intact.
    report = strict(clean)
    order = report["readings"][0]["snapshot"]["order"]
    if order["currency"] != "CNY" or order["refunded_minor"] != 2500:
        raise ValueError("UNEXPECTED_PRACTICE_REFUND")
    items = report["readings"][0]["snapshot"]["receipts"]
    if len(items) != 1 or items[0]["amount_minor"] != 2500:
        raise ValueError("UNEXPECTED_PRACTICE_RECEIPT")
    if kind in ("repeat", "conflict", "multi"):
        items.append(dict(items[0]))
    if kind == "simulated":
        order["refunded_minor"] -= 1
    elif kind in ("wrong", "conflict"):
        items[-1]["order_id"] = "synthetic-other-order"
    elif kind in ("multi", "different"):
        items[-1]["receipt_id"] = "synthetic-new-receipt"
    elif kind == "missing":
        del items[0]["receipt_id"]
    elif kind == "blank":
        items[0]["order_id"] = " "
    elif kind == "status":
        items[0]["status"] = "PENDING"
    elif kind == "absent":
        items.clear()
    elif kind != "repeat":
        raise ValueError("UNKNOWN_RECEIPT_CASE")
    return _resummarize(report)


def _resummarize(report):
    report["summary"] = summarize(report["session"], report["readings"])
    del report["content_sha256"]
    report["content_sha256"] = digest(report)
    return canonical(report)


def practice(output, *, receipts=False, config=False):
    if receipts and config:
        raise ValueError("CHOOSE_ONE_PRACTICE")
    target = new_directory(review_sessions.ROOT, output)
    with ExitStack() as cleanup:
        def directory(path):
            path.mkdir(mode=0o700)
            cleanup.callback(path.rmdir)
            return path

        evidence = directory(directory(target) / "evidence")
        owner, originals, scope = session_practice.capture(single=True)
        clean = originals["a-report.json"]
        inputs = {"clean": clean, "export": originals["a-export.json"]}
        selections = (
            ("consistent", "clean", ("clean", "export")),
            ("added", "clean", ("clean", "simulated")),
            ("retained", "simulated", ("clean", "simulated")),
            ("omitted", "simulated", ("clean",)),
        )
        if config:
            inputs.update({k: _config_variant(clean, k) for k in CONFIG_CASES})
            selections = [(k, "clean", ("clean", k)) for k in ("export", *CONFIG_CASES)]
            selections.append(("omitted", "changed", ("clean",)))
        elif receipts:
            inputs.update({k: _variant(clean, k) for k in RECEIPT_CASES if k != "export"})
            selections = [(k, k, ("clean",)) if k == "wrong" else (k, "clean", ("clean", k))
                          for k in RECEIPT_CASES]
        else:
            inputs["simulated"] = _variant(clean)
        cases = []
        for name, first, second in selections:
            folder = directory(evidence / name)
            files = {"a-witness.json": save_file(folder / "a-witness.json", originals["a-witness.json"], cleanup)}
            for key in sorted({first, *second}):
                filename = key + ".json"
                files[filename] = save_file(folder / filename, inputs[key], cleanup)

            def selection(keys):
                return session_practice._list(files, ["a-witness.json", *(key + ".json" for key in keys)])

            pins = []
            for role, data in (("before", selection([first])), ("review", selection(second)), ("scope", scope)):
                _, pin = save_file(folder / (role + ".json"), data, cleanup)
                pins.append(role + "=" + pin)
            cases.append((name, " ".join(pins)))
        suite = target / "suite.json"
        _, pin = save_file(suite, session_suite.registry(cases), cleanup)
        packet = session_exam.write_packet(suite, pin, evidence, target / "packet", cleanup)
        receipt = dict(packet, suite_sha256=pin, status="SYNTHETIC_READBACK_VARIANTS", sessions=1)
        if config:
            receipt["variants"] = {k: sha256(data).hexdigest() for k, data in inputs.items()}
        elif receipts:
            receipt["variants"] = {k: sha256(inputs[k]).hexdigest() for k in RECEIPT_CASES}
        else:
            receipt["simulated_sha256"] = sha256(inputs["simulated"]).hexdigest()
        save_file(target / "receipt.json", canonical(receipt) + b"\n", cleanup)
        cleanup.pop_all()
    return dict(receipt, owner_root=str(owner))


def _money(snapshot, key):
    if not snapshot:
        return "?"
    return _amount(snapshot, key, {"unknown_value": "?", "minor_units": "minor units"})


def _observations(evidence, details, receipt_rows, originals, include_config):
    # Details came from the verified comparison. Reopen only by the same original digest.
    paths = index_files(evidence)
    rows, verified = {}, {}

    def load(pin):
        if pin not in paths:
            raise ValueError("INVESTIGATION_DISAPPEARED")
        if pin not in verified:
            report = strict(read_report(paths[pin], pin))
            verified[pin] = report, digest(report)
        return verified[pin]

    for key, pair in details.items():
        domain = (pair[0] or pair[1])[1]["domain"]
        if domain != "order" and not (include_config and domain == "ops"):
            continue
        sources, reports, witnesses = {}, {}, {}
        for side, item in zip(("before", "review"), pair, strict=True):
            if not item:
                continue
            if originals:
                # A missing side, an unlisted Witness and an unavailable file mean different things.
                pin = item[0]["witness_sha256"]
                if pin is not None and pin not in witnesses.values():
                    if pin not in paths:
                        raise ValueError("WITNESS_DISAPPEARED")
                    read_report(paths[pin], pin)
                witnesses[side] = pin
            for reading in item[1]["readings"]:
                pin = reading["sha256"]
                if pin not in sources:
                    report, content = load(pin)
                    execution = _execution_snapshot(report["session"], domain)
                    saved, = (r["snapshot"] for r in report["readings"] if r["operation"] == key[1])
                    source = sources[pin] = dict(reading, selections=[])
                    if domain == "ops":
                        source["config"] = config_trace.trace(execution, saved, reports.get(content))
                    else:
                        source.update(execution=_money(execution and execution["order"], "refunded_minor"),
                                      order=_money(saved and saved["order"], "refunded_minor"),
                                      receipts=[_money(r, "amount_minor") for r in saved["receipts"]] if saved else [])
                        if receipt_rows:
                            source["receipt_trace"] = receipt_trace.trace(execution, saved, reports.get(content))
                    reports.setdefault(content, len(sources))
                sources[pin]["selections"].append(side)
        rows[key] = {"observations": list(sources.values())}
        if originals:
            rows[key]["witnesses"] = witnesses
    return rows


def audit(suite, pin, evidence, replies, *, receipt_rows=False, originals=False, include_config=False):
    observations = {}
    originals = originals or include_config

    def observe(name, result, details):
        observations[name] = _observations(evidence / name, details, receipt_rows or originals, originals, include_config)

    grading = session_exam.grade(suite, pin, evidence, replies, observe=observe)
    versions = [dict(version=v["version"], reply_sha256=v["reply_sha256"], status=v["status"],
                     missed=0, other=0) for v in grading["versions"]]
    refunds, configs = [], []
    if include_config:
        for version in versions:
            version.update(config_missed=0, config_other=0)
    for case in grading["cases"]:
        rows = observations[case["id"]]
        for slot in case["slots"]:
            key = slot["record_sha256"], slot["operation"]
            if key not in rows:
                continue
            config = key[1].endswith("-ops")
            prefix = "config_" if config else ""
            outcomes = []
            for version, cell in zip(versions, case["results"], strict=True):
                issues = [f for f in cell["findings"] if (f["record_sha256"], f["operation"]) == key]
                missed = any(f["code"] == "MISSED_HOLD" for f in issues)
                version[prefix + "missed"] += int(missed)
                version[prefix + "other"] += int(bool(issues) and not missed)
                outcomes.append("MISSED_HOLD" if missed else "DIFFERENCES" if issues else "MATCH")
            target = configs if config else refunds
            target.append(dict(slot, case=case["id"], outcomes=outcomes, **rows[key]))
    version = 3 if originals else 2 if receipt_rows else 1
    schema = f"runproof.refund-readback-audit/v{version}"
    return {"schema": COMBINED if include_config else schema, "status": grading["status"],
            "suite_sha256": grading["suite_sha256"], "exam_sha256": grading["exam_sha256"],
            "versions": versions, "refunds": refunds, "grading": grading, **({"configs": configs} if include_config else {})}


def summary(result, zh):
    lines = ["按退款题位统计，复查清单不代表实际时间顺序。匹配不授权重试。" if zh else
             "Refund positions only. Selection order is not an event clock. A match never authorizes retry."]
    if "configs" in result:
        lines = ["按操作题位统计。清单不代表时间顺序。匹配不授权重试。" if zh else
                 "Operation positions only. Selection order is not an event clock. A match never authorizes retry.",
                 "调查版本仅代表保存时的读回。收据不能证明当前版本。问号表示无法展示或缺值。" if zh else
                 "Saved observations only. Receipts cannot establish the live version. ? means withheld or missing."]
    if result["schema"] != "runproof.refund-readback-audit/v1":
        lines.append("收据行号从每份调查的 #1 开始。文件数和行数不能证明退款次数。" if zh else
                     "Rows restart at #1 per observation. Neither file nor row counts establish refund counts.")
    for v in result["versions"]:
        counts = (f"漏拦 {v['missed']} · 其他答错位置 {v['other']}" if zh else
                  f"Missed holds {v['missed']} · Other incorrect positions {v['other']}")
        if "configs" in result:
            counts = (f"配置漏拦 {v['config_missed']} · 其他答错位置 {v['config_other']} · 退款{counts}" if zh else
                      f"Config missed holds {v['config_missed']} · Other incorrect positions {v['config_other']} · Refund {counts}")
        lines.append(f"{v['version']} · {counts} · " + ("整卷 " if zh else "Whole reply ") + v["status"])
    for row in [*result.get("configs", []), *result["refunds"]]:
        lines.append(" · ".join([row["case"], row["id"], *row["outcomes"]]))
        if "witnesses" in row:
            lines.append("  " + row["operation"] + " · " + row["record_sha256"])
            for side, label in (("before", "初查"), ("review", "复查")):
                if side in row["witnesses"]:
                    witness = row["witnesses"][side] or ("清单未列出" if zh else "Not listed")
                    lines.append(f"  {label if zh else side} Witness · {witness}")
        for index, item in enumerate(row["observations"], 1):
            sides = item["selections"]
            where = " + ".join(("初查" if s == "before" else "复查") if zh else s for s in sides)
            if "config" in item:
                lines.append(f"  [{index}] " + " · ".join([where, item["effect"], *item["gaps"], *item["changes"], item["sha256"]]))
                lines.extend("    " + line for line in config_trace.explain(item["config"], zh))
                continue
            amounts = " / ".join(item["receipts"]) or "?"
            money = (f"执行 {item['execution']} · 订单 {item['order']} · 收据 {amounts}" if zh else
                     f"Execution {item['execution']} · Order {item['order']} · Receipts {amounts}")
            prefix = f"  [{index}] " if "receipt_trace" in item else "  "
            lines.append(prefix + " · ".join([where, money, item["effect"], *item["gaps"], item["sha256"]]))
            if "receipt_trace" in item:
                lines.extend("    " + note for note in receipt_trace.explain(item, zh))
    if not result["refunds"] and not result.get("configs"):
        lines.append("没有退款题位。" if zh else "No refund positions.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("practice", allow_abbrev=False)
    create.add_argument("--output", type=Path, required=True)
    exercise = create.add_mutually_exclusive_group()
    exercise.add_argument("--receipts", action="store_true", help="practice equal-amount receipt discrepancies")
    exercise.add_argument("--config", action="store_true", help="practice configuration version and receipt discrepancies")
    run = sub.add_parser("audit", allow_abbrev=False)
    run.add_argument("suite", type=Path)
    run.add_argument("pin")
    run.add_argument("evidence", type=Path)
    run.add_argument("--reply", nargs=3, required=True, action="append", metavar=("VERSION", "FILE", "SHA256"))
    run.add_argument("--summary", choices=("zh-CN", "en-US"))
    run.add_argument("--receipt-rows", action="store_true", help="include private per-observation receipt positions")
    run.add_argument("--originals", action="store_true", help="include receipt rows and per-selection Witness pins")
    run.add_argument("--include-config", action="store_true", help="audit both domains with original pins and receipt rows")
    run.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "practice":
            print(json.dumps(practice(args.output, receipts=args.receipts, config=args.config)))
            return 0
        separate(args.output, args.evidence, product_local_session.ROOT)
        result = audit(args.suite, args.pin, args.evidence, args.reply,
                       receipt_rows=args.receipt_rows, originals=args.originals, include_config=args.include_config)
        data = canonical(result) + b"\n"
        save_report(review_sessions.ROOT, args.output, data)
        receipt = {"status": result["status"], "report_sha256": sha256(data).hexdigest(),
                   "refund_positions": len(result["refunds"]), "versions": result["versions"]}
        if args.include_config:
            receipt["config_positions"] = len(result["configs"])
        if args.summary:
            print(summary(result, args.summary == "zh-CN"))
            print("SHA-256 " + receipt["report_sha256"])
        else:
            print(json.dumps(receipt))
        return 0 if result["status"] == "MATCH" else 2
    except (OSError, sqlite3.Error, ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Za-z_0-9-]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
