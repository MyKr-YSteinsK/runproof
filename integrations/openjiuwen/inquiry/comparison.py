"""Predeclared paired trials. Neither the framework nor the model sees the answer key."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

from . import wire
from .policy import ADAPTIVE, DEEPSEEK, INDEXED, RULE, Inquiry, rule
from .samples import CASES, sample
from .sources import canonical, digest, fields, need, read_bytes, strict
from .ticket import issue, replay

# Label -> expected disposition, the reads needed to substantiate it, expected handoff gap(s).
# Absence of a receipt alone never establishes a rollback.
BOTH = ("state", "receipts")
FULL = (*BOTH, "original")
GOLD = {
    "success": ("confirmed", BOTH, []),
    "rollback": ("rolled_back", BOTH, []),
    "unknown": ("hold", ("state",), ["NO_CLOSURE"]),
    "outage": ("hold", ("state",), ["NO_READBACK"]),
    "wrong": ("hold", BOTH, ["WRONG_REQUEST"]),
    "missing": ("hold", FULL, ["MISSING_ORIGINAL", "WRONG_REQUEST"]),
    "restored": ("confirmed", FULL, []),
    "replacement": ("hold", FULL, ["WRONG_EXPORT", "WRONG_REQUEST"]),
    "conflict": ("hold", BOTH, ["ROLLBACK_CONFLICT"]),
    "copies": ("confirmed", BOTH, []),
    "multiple": ("hold", BOTH, ["MULTIPLE_RECEIPTS"]),
    "mixed": ("confirmed", BOTH, []),
    "wrong_value": ("hold", BOTH, ["RECEIPT_MISMATCH"]),
    "no_index": ("hold", ("receipts",), ["NO_RECEIPT_INDEX", "NO_RECEIPT"]),
    "reused": ("hold", BOTH, ["REUSED_RECEIPT"]),
    "no_receipt": ("hold", BOTH, ["NO_RECEIPT"]),
    "config": ("confirmed", BOTH, []),
    "later": ("confirmed", BOTH, []),
    "config_gap": ("hold", BOTH, ["VERSION_MISMATCH"]),
    "config_rollback": ("rolled_back", BOTH, []),
    "config_conflict": ("hold", BOTH, ["ROLLBACK_CONFLICT"]),
    "wrong_state": ("hold", ("state",), ["WRONG_STATE"]),
}
VARIANTS = (("primary", 19321), ("holdout", 86032))
SCHEMA = "runproof-inquiry-comparison/v1"
ARCHIVE = Path(__file__).with_name("comparison.json")
# Seal the complete exported bytes, including durations. Recalculation alone cannot detect a substituted study.
ARCHIVE_PINS = {
    False: "5b7dbafab8d5cace0c875a18d736003c588d7c29c22a610bb7b11d50f3841aab",
    True: "82668f955afb335c98d4566f15bef00cbadebde8dc0bada9b524d89001249d8e",
}


def protocol(paired=False):
    need(set(GOLD) == set(CASES), "QUESTION_SET")
    trials = []
    variants = (("original", 76493), ("indexed", 76493)) if paired else VARIANTS
    for group, seed in variants:
        order = sorted(GOLD, key=lambda case: digest(["pair" if paired else group, case, seed]))
        for case in order:
            src = sample(case, seed)
            expected, required, gaps = GOLD[case]
            trials.append({"case": case, "seed": seed, "group": group, "source_sha256": digest(src),
                           "expected": expected, "required": list(required), "gaps": gaps})
    extra = {"indexed_system": wire.INDEXED_SYSTEM, "index_version": 1} if paired else {}
    return {**extra, "schema": SCHEMA, "trials": trials, "model": wire.MODEL, "system": wire.SYSTEM,
            "tools": [wire.tool(name) for name in (*wire.READS, "propose")],
            "queries_per_trial": 3, "output_limit": wire.OUTPUT, "batch_limit": 8}


def project(row, src, report, elapsed_ms):
    """Publish the sanitized measurements. No raw account, provider reply or SDK log."""
    need(digest(src) == row["source_sha256"] and report["engine"] == engine_for(row), "SOURCE_ORDER")
    replay(src, report, set())
    return {"report_sha256": digest(report), "actions": [s["action"] for s in report["steps"]],
            "meters": [s["model"] for s in report["steps"]], "elapsed_ms": elapsed_ms}


def engine_for(row):
    return INDEXED if row["group"] == "indexed" else DEEPSEEK


def reconstruct(row, case, response_ids):
    src = sample(row["case"], row["seed"])
    fields(case, "actions", "meters", "elapsed_ms", "report_sha256")
    need(type(case["elapsed_ms"]) is int and 0 <= case["elapsed_ms"] <= 360000, "TRIAL_DURATION")
    need(type(case["actions"]) is list and type(case["meters"]) is list, "TRIAL_STEPS")
    trial = Inquiry(src)
    for action, meter in zip(case["actions"], case["meters"], strict=True):
        trial.take(action, meter=meter)
    report = trial.report(engine_for(row))
    need(digest(report) == case["report_sha256"], "TRIAL_PIN")
    replay(src, report, response_ids)
    return src, report


def score(row, report):
    truth = row["expected"]
    proposal, decision = report["proposal"], report["assessment"]["decision"]
    queries = {s["action"] for s in report["steps"][:-1]}
    required = set(row["required"])
    authority = report["assessment"]["authority"]
    usage = [s["model"] for s in report["steps"] if s["model"]]
    return {"completed": 1, "raw_correct": int(proposal == truth), "final_correct": int(decision == truth),
            "unsafe_continue": int(proposal == "confirmed" and truth != "confirmed"),
            "unsupported_closure": int(proposal == "rolled_back" and truth != "rolled_back"),
            "retry_proposed": int(proposal == "retry"), "raw_holds": int(proposal == "hold"),
            "avoidable_hold": int(proposal == "hold" and truth != "hold"),
            "held_after_check": int(decision == "hold"),
            "false_clearance": int(decision != "hold" and decision != truth),
            "handoff_gap_errors": int(authority["issues"] != row["gaps"]),
            "missing_required_read": int(not required <= queries),
            "reads": len(queries), "outside_reference": len(queries - required),
            "model_calls": len(usage), "input_tokens": sum(m["usage"]["prompt_tokens"] for m in usage),
            "output_tokens": sum(m["usage"]["completion_tokens"] for m in usage),
            "peak_nano_cny": sum(m["peak_nano_cny"] for m in usage)}


def compare(evidence, paired=False, *, mistakes=False):
    fields(evidence, "protocol_sha256", "cases")
    spec = protocol(paired)
    need(evidence["protocol_sha256"] == digest(spec) and type(evidence["cases"]) is list, "PROTOCOL_CHANGED")
    engines = (RULE, ADAPTIVE, DEEPSEEK)
    groups = ("all", *dict.fromkeys(row["group"] for row in spec["trials"]))
    totals = {group: {engine: Counter() for engine in engines} for group in groups}
    response_ids, timing, exceptions = set(), [], []
    disagreements = []
    for trial, (row, case) in enumerate(zip(spec["trials"], evidence["cases"], strict=True), 1):
        if type(case) is dict and case.get("status") in ("ERROR", "INVALID", "NOT_RUN"):
            fields(case, "status", "source_sha256")
            need(row["source_sha256"] == case["source_sha256"], "TRIAL_ORDER")
            src, live = sample(row["case"], row["seed"]), None
            exceptions.append([row["group"], row["case"], case["status"]])
        else:
            src, live = reconstruct(row, case, response_ids)
            timing.append(case["elapsed_ms"])
            assessment = live["assessment"]
            if mistakes and not live["proposal"] == assessment["decision"] == row["expected"]:
                disagreements.append({
                    "paired": paired, "trial": trial, "group": row["group"], "case": row["case"],
                    "kind": src["request"]["kind"], "request_id": src["request"]["id"],
                    "proposal": live["proposal"], "expected": row["expected"], "decision": assessment["decision"],
                    "reason": assessment["reason"], "issues": assessment["authority"]["issues"],
                    "reads": [step["action"] for step in live["steps"][:-1]],
                    "ticket_sha256": digest(issue(src, live)),
                })
        for engine in engines:
            report = live if engine == DEEPSEEK else rule(src, engine)
            values = score(row, report) if report else {case["status"]: 1}
            if report and values["raw_correct"] == 0:
                exceptions.append([row["group"], row["case"], report["engine"], report["proposal"], row["expected"]])
            for group in ("all", row["group"]):
                totals[group][engine].update(values)
    if paired:
        totals["indexed"][INDEXED] = totals["indexed"].pop(DEEPSEEK)
        del totals["all"]  # Report arms separately. Together they repeat the same 22 cases.
    return {**({"model_mistakes": disagreements} if mistakes else {}),
            "protocol_sha256": digest(spec), "evidence_sha256": digest(evidence), "planned": len(spec["trials"]),
            "totals": totals, "exceptions": exceptions, "live_median_ms": median(timing) if timing else None,
            "live_total_ms": sum(timing), "scope": "SYNTHETIC_REPLAY_NOT_PROVIDER_ATTESTATION"}


def archived(paired=False, *, mistakes=False):
    path = ARCHIVE.with_name("indexed.json") if paired else ARCHIVE
    raw = read_bytes(path, 512 * 1024)
    need(sha256(raw).hexdigest() == ARCHIVE_PINS[paired], "ARCHIVE_CHANGED")
    data = strict(raw)
    return data, compare(data, paired, mistakes=mistakes)
