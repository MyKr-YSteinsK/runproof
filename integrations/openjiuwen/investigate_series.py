"""Investigate 2 to 8 independently pinned handoffs, in the order provided."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import sys
from pathlib import Path

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

from .batch_handoff import verify_with_index
from .batch_report import MAX_BYTES, new_report_target, read_report, save_report
from .brief_comparison import MAX_BRIEF_BYTES, compare_briefs, describe_comparison, verify_comparison
from .compare_saved_batches import _identity, _key_cases, _observations
from .manual_receipt import verify_against
from .request_history import _need, check_brief_graph, check_history_engine, next_step
from .review_batch import ROOT, acknowledge_manual, requires_manual_review
from .series_kit import MAX_BATCHES, MAX_RECEIPTS, bundle, originals


MAX_DOSSIER_BYTES = (MAX_BATCHES + 4) * MAX_BYTES
SCHEMA = "runproof.investigation-series/v1"
OPPOSITE = {"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}


def read_series(handoffs):
    if not 2 <= len(handoffs) <= MAX_BATCHES:
        raise ValueError("SERIES_SIZE_OUT_OF_RANGE")
    if len({pin.lower() for _, pin in handoffs}) != len(handoffs):
        raise ValueError("SERIES_DUPLICATE_HANDOFF")
    return [verify_with_index(directory, pin.lower(), include_index=True) for directory, pin in handoffs]


def _conflicts(identified):
    """Compare only readings for the same anchored write, including within a batch."""
    opposed = set()
    groups = {}
    for number, identity, evidence in identified:
        observations = list(_observations(evidence))
        if any(item.get("reason") == "CONTRADICTORY_EVIDENCE" for item in observations):
            opposed.add(number)
        group = groups.setdefault(identity or ("unmatched", number), {})
        for item in observations:
            if item["status"] in OPPOSITE:
                group.setdefault(item["status"], set()).add(number)
    for group in groups.values():
        if OPPOSITE <= group.keys():
            opposed.update(*group.values())
    return sorted(opposed)


def _proofs(tool, item):
    if tool == "inspect_saved_request":
        if not requires_manual_review(item):
            pair = (item.get("investigation", {}).get("sha256"), item.get("witness", {}).get("sha256"))
            if all(pair):
                yield pair
    else:
        for sample in _observations(item):
            if sample["status"] in OPPOSITE and sample.get("snapshotSha256"):
                yield sample["snapshotSha256"]


def _repeated_proofs(tool, observed, manual):
    """Index original evidence, never registration paths, entry pins or directory names."""
    groups = {}
    for number, item in observed:
        for proof in _proofs(tool, item):
            groups.setdefault(proof, set()).add(number)
    repeats = [sorted(numbers) for numbers in groups.values() if len(numbers) > 1]
    if not manual:
        return repeats, False
    # Once a different confirming document is available, re-reading an older one
    # does not invalidate it. Distinct bytes alone establish no collection time.
    boundary = manual[-1]
    recent = [numbers for numbers in groups.values() if max(numbers) > boundary]
    return repeats, bool(recent) and all(min(numbers) <= boundary for numbers in recent)


def trace_case(tool, request, batches):
    observed = [(i, entry["evidence"]) for i, entry in enumerate(batches, 1) if entry]
    identified = [(i, _identity(tool, item), item) for i, item in observed]
    identities = {value for _, value, _ in identified}
    conflicts = _conflicts(identified)
    last, current = observed[-1]
    manual = [i for i, item in observed if requires_manual_review(item)]
    repeated, only_old = _repeated_proofs(tool, observed, manual)
    held = True
    if len(identities - {None}) > 1:
        verdict = "ORIGINAL_IDENTITY_MISMATCH"
    elif None in identities:
        verdict = "ORIGINAL_IDENTITY_UNAVAILABLE"
    elif conflicts:
        verdict = "CONTRADICTORY_EVIDENCE"
    elif last in manual:
        verdict = "REOPENED" if len(manual) < len(observed) else "PENDING"
    elif only_old:
        verdict = "REUSED_EVIDENCE"
    else:
        held = False
        verdict = "CONFIRMED_AFTER_REVIEW" if manual else current["status"]
    need = _need({"tool": tool, "comparison": verdict, "requires_manual_review": held,
                  "after": batches[last - 1]}, [])
    return {"tool": tool, "request_id": request, "batches": batches, "last_seen": last,
            "verdict": verdict, "conflict_batches": conflicts, "manual_batches": manual,
            "repeated_proofs": repeated, "needed": "distinct" if verdict == "REUSED_EVIDENCE" else need,
            "requires_manual_review": held,
            "action": "MANUAL_REVIEW_NO_REPLAY" if held else "REVIEW_SAVED_EVIDENCE"}


def _records(verified, receipts):
    if len(receipts) > MAX_RECEIPTS:
        raise ValueError("SERIES_TOO_MANY_RECEIPTS")
    indexed = {review["handoff"]["index_sha256"]: review for review, _ in verified}
    numbers = {key: i for i, key in enumerate(indexed, 1)}
    # Even a duplicate supplied under another filename must pass its own pin check.
    accepted = {}
    for path, pin in receipts:
        pin = pin.lower()
        raw = read_report(Path(path), pin)
        index, requests = verify_against(raw, indexed)
        accepted[(numbers[index], pin)] = set(requests)
    return [({"batch": number, "sha256": pin}, accepted[number, pin]) for number, pin in sorted(accepted)]


def _receipt_state(row, records):
    if not row["requires_manual_review"]:
        return "NOT_PENDING"
    # A receipt for a single batch cannot acknowledge a finding made across batches.
    if row["verdict"] not in {"PENDING", "REOPENED"}:
        return "SERIES_REVIEW"
    last = row["last_seen"]
    if any(item["batch"] == last for item in row["records"]):
        return "RECORDED"
    return "UNLISTED" if any(item["batch"] == last for item, _ in records) else "UNCHECKED"


def investigate(verified, receipts=()):
    batches = [_key_cases(review["cases"], (case["entry.json"] for case in index["cases"]))
               for review, index in verified]
    keys = dict.fromkeys(key for batch in batches for key in batch)
    cases = [trace_case(*key, [batch.get(key) for batch in batches]) for key in keys]
    records = _records(verified, receipts)
    queue = {"RECORDED": 0, "UNLISTED": 0, "UNCHECKED": 0, "SERIES_REVIEW": 0}
    for row in cases:
        key = (row["tool"], row["request_id"])
        row["records"] = [item for item, selected in records if key in selected]
        row["receipt"] = _receipt_state(row, records)
        if row["requires_manual_review"]:
            queue[row["receipt"]] += 1
    pending = sum(queue.values())
    return {"status": "MANUAL_REVIEW_REQUIRED" if pending else "SERIES_CHECKED",
            "handoffs": [review["handoff"] for review, _ in verified],
            "queue": queue, "receipts": [item for item, _ in records],
            "checked": len(cases), "pending": pending, "cases": cases, "provider_requests": 0}


def select_case(series, key):
    if key is None:
        return series | {"scope": "ALL"}
    cases = [case for case in series["cases"] if case["tool"] + ":" + case["request_id"] == key]
    if len(cases) != 1:
        raise ValueError("REQUEST_NOT_IN_SERIES")
    sources = [{field: value for field, value in source.items() if field != "index_json"}
               for source in series["handoffs"]]
    return series | {"scope": "ONE", "cases": cases, "handoffs": sources}


def dossier_bytes(selected):
    raw = canonical({"schema": SCHEMA, "series": selected}) + b"\n"
    if len(raw) > MAX_DOSSIER_BYTES:
        raise ValueError("SERIES_DOSSIER_TOO_LARGE")
    return raw


def assess_loss(series):
    """Exclude one source at a time. These diagnostics never replace verified actions."""
    count = len(series["handoffs"])
    if count < 3:
        raise ValueError("SERIES_LOSS_REQUIRES_THREE_BATCHES")
    outcomes = []
    for i in range(count):
        changed = []
        hidden = 0
        for row in series["cases"]:
            if row["batches"][i] is None:
                continue
            remaining = row["batches"][:i] + row["batches"][i + 1:]
            held = row["requires_manual_review"]
            reduced = trace_case(row["tool"], row["request_id"], remaining) if any(remaining) else None
            if reduced is None:
                impact = "REQUEST_MISSING"
            elif held and not reduced["requires_manual_review"]:
                impact = "HOLD_MISSED"
            elif not held and reduced["requires_manual_review"]:
                impact = "CONFIRMATION_LOST"
            elif row["conflict_batches"] and not reduced["conflict_batches"]:
                impact = "CONFLICT_HIDDEN"
            else:
                continue
            hidden += int(held and impact in {"REQUEST_MISSING", "HOLD_MISSED"})
            changed.append({"tool": row["tool"], "request_id": row["request_id"], "impact": impact,
                            "original": row["verdict"], "simulated": reduced["verdict"] if reduced else None})
        outcomes.append({"omitted_batch": i + 1, "missed_holds": hidden, "changes": changed})
    return {"scope": series["scope"], "simulation_only": True, "batches": outcomes}


@contextmanager
def _verified_materials(kit):
    """Keep the same checked originals available for a rejected comparison."""
    with originals(ROOT, kit) as (handoffs, receipts, expected):
        batches = read_series(handoffs)
        current = investigate(batches, receipts)
        if dossier_bytes(select_case(current, None)) != expected:
            raise ValueError("SERIES_KIT_RESULT_MISMATCH")
        yield current, batches, handoffs, receipts


def verify_kit(kit):
    """Ignore the supplied verdict until all source bytes reproduce the complete dossier."""
    with _verified_materials(kit) as (current, *_):
        return current


def _brief_reading(sample):
    # Do not forward free text, registration details, paths or proof identifiers.
    fields = ("status", "reason", "beforeVersion", "originalVersion", "currentVersion", "pair", "task_completion")
    result = {field: sample[field] for field in fields if field in sample}
    if "saved_readback" in sample:
        result["saved_readback"] = [{"domain": row["domain"], "effect": row["effect"]}
                                    for row in sample["saved_readback"]]
    return result


def _brief_batch(entry):
    if entry is None:
        return None
    evidence = entry["evidence"]
    result = _brief_reading(evidence)
    if "additional" in evidence:
        result["comparable"] = evidence.get("comparable") is True
        result["original"] = _brief_reading(evidence["original"])
        if result["comparable"]:
            result["additional"] = _brief_reading(evidence["additional"])
    return {"evidence": result}


def read_brief(kit, key):
    """Select one request on the verifier side before invoking an external framework."""
    if not key:
        raise ValueError("REQUEST_NOT_IN_SERIES")
    return _brief(select_case(verify_kit(kit), key), kit[1].lower())


def _brief(selected, pin):
    row, = selected["cases"]
    fields = ("tool", "request_id", "verdict", "conflict_batches", "repeated_proofs", "last_seen",
              "manual_batches", "needed", "requires_manual_review", "action", "receipt")
    case = {field: row[field] for field in fields}
    case["batches"] = [_brief_batch(item) for item in row["batches"]]
    case["recorded_batches"] = sorted({record["batch"] for record in row["records"]})
    return {"schema": "runproof.investigation-brief/v1", "scope": "ONE", "status": selected["status"],
            "checked": selected["checked"], "pending": selected["pending"], "cases": [case],
            "kit": {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin},
            "dossier_sha256": sha256(dossier_bytes(selected)).hexdigest(),
            "issuer": "NOT_ESTABLISHED", "write_authorized": False, "provider_requests": 0}


def _omission_candidates(materials, key, hints):
    """Scan each omission once. A dossier digest only narrows the search."""
    full, batches, handoffs, receipts = materials
    if len(batches) < 3 or not hints:
        return {}
    found = {}
    requested = select_case(full, key)["cases"][0]
    for i in range(len(batches)):
        # The verified dossier binds the order of receipts, including multiple receipts per batch.
        kept = [r for r, item in zip(receipts, full["receipts"], strict=True) if item["batch"] != i + 1]
        reduced = investigate(batches[:i] + batches[i + 1:], kept)
        if not any((row["tool"], row["request_id"]) == (requested["tool"], requested["request_id"])
                   for row in reduced["cases"]):
            continue
        selected = select_case(reduced, key)
        pin = sha256(dossier_bytes(selected)).hexdigest()
        if pin not in hints:
            continue
        # Retained index digests are unique and ordered. Only this omission can produce this dossier.
        raw = bundle(ROOT, handoffs[:i] + handoffs[i + 1:], kept, dossier_bytes(select_case(reduced, None)))
        partial = _brief(selected, sha256(raw).hexdigest())
        before, after = _holds(full), _holds(reduced)
        found[pin] = partial, {
            "batch": i + 1, "pending": reduced["pending"], "missed_holds": len(before - after),
            "added_holds": len(after - before), "original": requested["verdict"],
            "simulated": selected["cases"][0]["verdict"],
        }
        if len(found) == len(hints):
            break
    return found


def _holds(series):
    return {(item["tool"], item["request_id"]) for item in series["cases"] if item["requires_manual_review"]}


def _check_replies(args):
    with _verified_materials(args.kit) as materials:
        expected = _brief(select_case(materials[0], args.investigate_key), args.kit[1].lower())

        def candidates(hints):
            return _omission_candidates(materials, args.investigate_key, hints)

        if args.check_comparison:
            target = (ROOT, *args.recover_brief) if args.recover_brief else None
            return verify_comparison(expected, args.check_comparison, recover=target, candidates=candidates)
        output = (ROOT, args.save_comparison) if args.save_comparison else None
        return compare_briefs(expected, args.compare_brief, save_to=output, candidates=candidates)


def save_brief(root, path, checked):
    """Store only the tool result, leaving the file digest outside the captured bytes."""
    raw = canonical(checked) + b"\n"
    if len(raw) > MAX_BRIEF_BYTES:
        raise ValueError("SERIES_BRIEF_TOO_LARGE")
    save_report(root, path, raw)
    return checked | {"saved_brief": {"status": "SAVED", "bytes": len(raw), "sha256": sha256(raw).hexdigest()}}


def _dossier(args):
    if args.check_comparison or args.compare_brief:
        return _check_replies(args)
    stored = None
    if args.verify_dossier is not None:
        stored = read_report(args.verify_dossier, args.dossier_sha256, maximum=MAX_DOSSIER_BYTES)
    for output in (args.save_dossier, args.save_kit, args.audit_dir):
        if output is not None and any(output.resolve().is_relative_to(Path(directory).resolve())
                                      for directory, _ in args.handoff or []):
            raise ValueError("SERIES_OUTPUT_OVERLAPS_HANDOFF")
    target = args.save_dossier or args.save_kit or args.save_brief
    if target and args.audit_dir:
        path, audit = target.resolve(), args.audit_dir.resolve()
        if path.is_relative_to(audit) or audit.is_relative_to(path):
            raise ValueError("SERIES_OVERLAPPING_OUTPUTS")
    if args.agent_brief:
        if args.save_brief:
            new_report_target(ROOT, args.save_brief)
        selected = read_brief(args.kit, args.investigate_key)
        if args.engine == "langgraph":
            selected["engine"] = check_brief_graph(selected, acknowledge_manual if args.acknowledge_manual else None)
        elif args.engine != "direct":
            selected["engine"] = check_history_engine(selected, args.engine, args.audit_dir)
        return save_brief(ROOT, args.save_brief, selected) if args.save_brief else selected
    current = verify_kit(args.kit) if args.kit else investigate(read_series(args.handoff), args.receipt)
    selected = select_case(current, args.investigate_key)
    raw = dossier_bytes(selected)
    if stored is not None and stored != raw:
        raise ValueError("SERIES_DOSSIER_RESULT_MISMATCH")
    impact = assess_loss(selected) if args.assess_loss else None
    kit = bundle(ROOT, args.handoff, args.receipt, raw) if args.save_kit is not None else None
    if args.engine != "direct":
        selected["engine"] = check_history_engine(selected, args.engine, args.audit_dir)
    if args.save_dossier is not None:
        save_report(ROOT, args.save_dossier, raw)
    if args.save_dossier is not None or stored is not None:
        status = "SAVED" if stored is None else "VERIFIED_BY_RECOMPUTATION"
        selected["dossier"] = {"status": status, "sha256": sha256(raw).hexdigest()}
    if kit is not None:
        save_report(ROOT, args.save_kit, kit)
        selected["kit"] = {"status": "SAVED", "sha256": sha256(kit).hexdigest()}
    if args.kit is not None:
        selected["kit"] = {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": args.kit[1].lower()}
    if impact is not None:
        selected["loss_assessment"] = impact
    return selected


def describe(series, locale):
    def label(zh, en):
        return zh if locale == "zh-CN" else en

    receipts = {
        "RECORDED": label("最近待办已列入回执", "Last hold recorded"),
        "UNLISTED": label("本批回执未列出", "Absent from supplied receipts"),
        "UNCHECKED": label("最近待办未核回执", "No receipt checked for last hold"),
        "SERIES_REVIEW": label("需跨批核对，单批回执无法解除", "Cross-batch review remains"),
        "NOT_PENDING": label("此笔无待办", "No hold on this request"),
    }
    for case in series["cases"]:
        yield f'{case["tool"]} / {case["request_id"]} · {case["verdict"]}'
        for i, entry in enumerate(case["batches"], 1):
            status = entry["evidence"]["status"] if entry else label("未列入", "Absent")
            conflict = label(" · 冲突", " · Conflict") if i in case["conflict_batches"] else ""
            yield label(f"  第 {i} 批", f"  Batch {i}") + f" · {status}{conflict}"
        for group in case["repeated_proofs"]:
            yield label("  复用同一份证据的批次 ", "  Repeated evidence in batches ") + ", ".join(map(str, group))
        yield receipts[case["receipt"]] + " · " + next_step(case["needed"], locale)
    pending, checked = series["pending"], series["checked"]
    yield label(f"整组 {checked} 笔，仍有 {pending} 笔待人工。", f"Checked {checked} requests. {pending} pending.")
    if pending:
        yield label("暂停相关写入，不要重发。", "Hold affected writes. Do not replay.")


_VERDICTS = {
    "CONTRADICTORY_EVIDENCE": ("证据冲突", "conflicting evidence"),
    "ORIGINAL_IDENTITY_MISMATCH": ("原请求身份不同", "different original requests"),
    "ORIGINAL_IDENTITY_UNAVAILABLE": ("缺少原请求身份", "missing original identity"),
    "REUSED_EVIDENCE": ("重复使用旧证据", "reused evidence"),
    "REOPENED": ("再次待人工", "reopened"),
    "PENDING": ("仍缺证据", "missing evidence"),
    "CONFIRMED_AFTER_REVIEW": ("补件后已确认", "confirmed after review"),
    "CONFIRMED_COMMITTED": ("保存已确认", "save confirmed"),
    "CONFIRMED_ROLLED_BACK": ("回滚已确认", "rollback confirmed"),
    "SAVED_EFFECTS_CONFIRMED": ("效果已确认", "effects confirmed"),
}


def _verdict_label(code, locale):
    return _VERDICTS.get(code, ("请查看原件", "check the originals"))[0 if locale == "zh-CN" else 1]


def _describe_omission(gap, locale):
    batch, replies, pending = gap["batch"], gap["replies"], gap["pending"]
    missed, added = gap["missed_holds"], gap["added_holds"]

    full, reduced = _verdict_label(gap["original"], locale), _verdict_label(gap["simulated"], locale)
    if locale == "zh-CN":
        yield f"去掉第 {batch} 批及对应回执，可以重现收到的 {replies} 份回复。请核对该批原件和交接范围。"
        yield f"只用其余材料有 {pending} 笔待人工，会漏掉 {missed} 笔，另增 {added} 笔。"
        yield f"本笔完整判断为「{full}」，缺批时为「{reduced}」。这不能证明工具实际收到了哪些材料。"
    else:
        yield f"Omitting batch {batch} and its receipts reproduces the replies ({replies}). Check that batch and scope."
        yield f"The reduced set has {pending} on hold. It misses {missed} and adds {added}."
        yield f"The full finding is “{full}”. Without that batch it is “{reduced}”. Actual tool inputs remain unknown."


def _describe_scopes(mixed, locale):
    zh = locale == "zh-CN"

    def labels(positions):
        return ", ".join(f"#{i}" for i in positions)

    yield ("这些回复与不同范围的材料相符。各组待办可能重叠，请不要相加。" if zh else
           "The replies match different sets of evidence. Do not add the counts. Holds can overlap.")
    if mixed["complete"]:
        rows = labels(mixed["complete"])
        yield f"{rows} · 完整材料" if zh else f"{rows} · Full evidence"
    for gap in mixed["omissions"]:
        files, batch, pending = labels(gap["positions"]), gap["batch"], gap["pending"]
        missed, added = gap["missed_holds"], gap["added_holds"]
        finding = _verdict_label(gap["simulated"], locale)
        if zh:
            yield f"{files} · 去掉第 {batch} 批及回执能重现 · {finding} · 待人工 {pending} 笔，漏掉 {missed} 笔，另增 {added} 笔"
        else:
            yield f"{files} · Reproduced without batch {batch} and its receipts · {finding} · {pending} on hold, {missed} missed, {added} added"
    full = _verdict_label(mixed["omissions"][0]["original"], locale)
    yield (f"完整材料中本笔为「{full}」。这不能证明工具实际收到过哪些材料。" if zh else
           f"Full finding for this request · {full}. Actual tool inputs remain unknown.")


def describe_loss(impact, locale):
    for row in impact["batches"]:
        count, batch = row["missed_holds"], row["omitted_batch"]
        yield (f"仅模拟当前可见请求，若缺第 {batch} 批会漏掉 {count} 笔待办。"
               if locale == "zh-CN" else f"Simulation on visible requests. Omitting batch {batch} hides {count} holds.")
        for item in row["changes"]:
            yield f'  {item["tool"]} / {item["request_id"]} · {item["impact"]}'


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(self, "supply this option only once")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--handoff", nargs=2, action="append", metavar=("DIRECTORY", "INDEX_SHA256"),
                        help="repeat in handoff order, earliest first")
    inputs.add_argument("--kit", nargs=2, action=Once, metavar=("FILE", "SHA256"),
                        help="recheck an entire evidence kit from its embedded originals")
    parser.add_argument("--receipt", nargs=2, action="append", default=[], metavar=("FILE", "SHA256"),
                        help="include a pinned manual receipt from any listed batch, up to 32 files")
    parser.add_argument("--investigate-key", action=Once, metavar="TOOL:REQUEST_ID",
                        help="show one request, retaining total counts and the status of the whole series")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--check-comparison", nargs=2, action=Once, metavar=("FILE", "SHA256"),
                        help="reconstruct every captured reply against the verified originals")
    output.add_argument("--compare-brief", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="compare up to five captured tool replies to the independently verified request")
    output.add_argument("--agent-brief", action="store_true",
                        help="give a read-only tool just the selected facts, kept holds and group totals")
    output.add_argument("--save-dossier", type=Path, action=Once, help="new JSON file under .local")
    output.add_argument("--save-kit", type=Path, action=Once,
                        help="include ALL originals and local registration details in a new .local JSON file")
    output.add_argument("--verify-dossier", type=Path, action=Once, help="compare to this file after recomputation")
    parser.add_argument("--dossier-sha256", type=str.lower, action=Once, help="trusted digest for --verify-dossier")
    parser.add_argument("--save-brief", type=Path, action=Once, help="capture the selected tool reply under .local")
    parser.add_argument("--save-comparison", type=Path, action=Once, help="save matched replies together under .local")
    parser.add_argument("--recover-brief", nargs=2, action=Once, metavar=("SOURCE", "FILE"),
                        help="recover one exact reply from a fully checked comparison into a new .local file")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"), action=Once, help="print triage instructions to stderr")
    parser.add_argument("--assess-loss", action="store_true",
                        help="simulate omitting each handoff from a series of 3 or more, preserving all current holds")
    parser.add_argument("--engine", choices=("direct", "openjiuwen", "pydantic-ai", "langgraph"), action=Once)
    parser.add_argument("--acknowledge-manual", action="store_true",
                        help="let an operator retain group holds during the LangGraph pause")
    parser.add_argument("--audit-dir", type=Path, action=Once, help="new .local audit directory for openJiuwen")
    args = parser.parse_args(argv)
    if args.kit and (args.receipt or args.save_kit):
        parser.error("--kit supplies all receipts and cannot be combined with --save-kit")
    if args.save_kit and args.investigate_key is not None:
        parser.error("--save-kit contains all originals. Use --save-dossier for a selected request")
    if args.agent_brief and (not args.kit or not args.investigate_key or args.assess_loss):
        parser.error("--agent-brief requires --kit and --investigate-key without --assess-loss")
    if args.save_brief and not args.agent_brief:
        parser.error("--save-brief requires --agent-brief")
    args.engine = args.engine or "direct"
    if (args.compare_brief or args.check_comparison) and (
            not args.kit or not args.investigate_key or args.assess_loss or args.engine != "direct"):
        parser.error("brief comparison requires direct --kit and --investigate-key without --assess-loss")
    if args.save_comparison and not args.compare_brief:
        parser.error("--save-comparison requires --compare-brief")
    if args.recover_brief and not args.check_comparison:
        parser.error("--recover-brief requires --check-comparison")
    if args.engine == "langgraph" and not args.agent_brief:
        parser.error("--engine langgraph requires --agent-brief")
    if args.acknowledge_manual and args.engine != "langgraph":
        parser.error("--acknowledge-manual requires --engine langgraph")
    if (args.engine == "openjiuwen") != (args.audit_dir is not None):
        parser.error("--audit-dir is required only for openjiuwen")
    if (args.verify_dossier is None) != (args.dossier_sha256 is None):
        parser.error("--verify-dossier and --dossier-sha256 are required together")
    try:
        series = _dossier(args)
    except ImportError:
        print(json.dumps({"status": "REJECTED", "reason": "SAVED_BATCH_ENGINE_UNAVAILABLE"}))
        return 3
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SERIES_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    if args.summary and "comparison" in series:
        for line in describe_comparison(series["comparison"], args.summary):
            print(line, file=sys.stderr)
    if series["status"] == "REJECTED":
        if args.summary:
            if "possible_omission" in series:
                for line in _describe_omission(series["possible_omission"], args.summary):
                    print(line, file=sys.stderr)
            if "mixed_scopes" in series:
                for line in _describe_scopes(series["mixed_scopes"], args.summary):
                    print(line, file=sys.stderr)
            count = series["original_pending"]
            message = (f"比对未通过。原件仍有 {count} 笔待人工，不要重发。" if args.summary == "zh-CN"
                       else f"Comparison rejected. Originals show {count} pending. Do not replay.")
            print(message, file=sys.stderr)
        print(json.dumps(series, ensure_ascii=False, sort_keys=True))
        return 3
    if args.summary:
        for line in describe(series, args.summary):
            print(line, file=sys.stderr)
        if args.assess_loss:
            for line in describe_loss(series["loss_assessment"], args.summary):
                print(line, file=sys.stderr)
    print(json.dumps(series, ensure_ascii=False, sort_keys=True))
    return 2 if series["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
