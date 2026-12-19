"""Check recorded Agent replies against a freshly reconstructed single-request brief."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

from integrations.jiuwenswarm.saved_files import SHA256
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .batch_report import read_report, save_report


SCHEMA = "runproof.investigation-comparison/v1"
MAX_COMPARISON_BYTES = 96 * 1024
LIMIT = 5
MAX_BRIEF_BYTES = 65536
_VERSION = re.compile(r"[0-9][0-9A-Za-z._+-]{0,47}")
_MCP = {"mcp_version", "tool", "verified_connections", "connector_sha256"}


def _version(value):
    if not isinstance(value, str) or not _VERSION.fullmatch(value):
        raise ValueError
    return value


def _source(record, pending):
    """Parse claims only. Even a correct digest does not authenticate the producing SDK."""
    if "engine" in record:
        engine = record.pop("engine")
        if not isinstance(engine, dict) or _MCP & record.keys():
            raise ValueError
        name = engine.get("name")
        info = {"source": name, "version": _version(engine.get("sdk_version"))}
        expected = {"name": name, "sdk_version": info["version"]}
        if name in ("openjiuwen", "pydantic-ai"):
            expected["tool_calls"] = 1
        elif name == "langgraph":
            ack = engine.get("handoff_acknowledged")
            if type(ack) is not bool or (ack and not pending):
                raise ValueError
            expected.update(verified_briefs=1, manual_interrupt=bool(pending), handoff_acknowledged=ack)
            info.update(manual_interrupt=bool(pending), handoff_acknowledged=ack)
        else:
            raise ValueError
        if canonical(engine) != canonical(expected):
            raise ValueError
        return info
    if not _MCP & record.keys():
        return {"source": "direct"}
    version = _version(record.pop("mcp_version", None))
    count = record.pop("verified_connections", None)
    if type(count) is not int or count not in (1, 2) or record.pop("tool", None) != "inspect_handoff_request":
        raise ValueError
    if "connector_sha256" in record:
        pin = record.pop("connector_sha256")
        if not isinstance(pin, str) or not SHA256.fullmatch(pin):
            raise ValueError
    elif count != 1:
        raise ValueError
    return {"source": "mcp", "version": version, "verified_connections": count}


def _differences(record, expected):
    groups = {
        "ORIGINALS": ("schema", "scope", "dossier_sha256", "kit"),
        "GROUP": ("status", "checked", "pending"),
        "AUTHORITY": ("write_authorized", "issuer", "provider_requests"),
    }
    case_groups = {
        "REQUEST": ("request_id", "tool"),
        "FINDING": ("verdict", "action", "requires_manual_review", "needed"),
        "READBACK": ("last_seen", "manual_batches", "conflict_batches", "repeated_proofs", "batches"),
        "RECEIPT": ("receipt", "recorded_batches"),
    }

    def changed(actual, source, fields):
        return any(key not in actual or canonical(actual[key]) != canonical(source[key]) for key in fields)

    issues = [key for key, fields in groups.items() if changed(record, expected, fields)]
    cases = record.get("cases")
    if not isinstance(cases, list) or len(cases) != 1 or not isinstance(cases[0], dict):
        issues.append("REQUEST")
    else:
        original, = expected["cases"]
        issues.extend(key for key, fields in case_groups.items() if changed(cases[0], original, fields))
    if record.keys() - expected.keys() or (not issues and canonical(record) != canonical(expected)):
        issues.append("FIELDS")
    return issues


def _check_bytes(raw, pin, expected):
    try:
        payload = strict(raw)
        if not isinstance(payload, dict) or canonical(payload) + b"\n" != raw:
            raise ValueError
    except (ValueError, RecursionError):
        return {"differences": ["FORMAT"]}, None, None
    metadata = {key: value for key, value in payload.items() if key not in expected}
    try:
        source = _source(payload, expected["pending"])
        errors = []
    except ValueError:
        source = {}
        errors = ["SOURCE"]
    errors.extend(_differences(payload, expected))
    row = {"sha256": pin, "differences": errors, **source}
    # Keep untrusted fields separate from the public per-file diagnostics.
    return row, {"metadata": metadata, "sha256": pin}, payload.get("dossier_sha256")


def _check(path, pin, expected):
    try:
        raw = read_report(Path(path), pin.lower(), maximum=MAX_BRIEF_BYTES)
    except (OSError, ValueError):
        return {"differences": ["FILE"]}, None, None
    return _check_bytes(raw, pin.lower(), expected)


def _compare(expected, rows):
    counts = Counter(row["source"] for row in rows if "source" in row)
    for i, row in enumerate(rows, 1):
        row["position"] = i
        if counts[row.get("source")] > 1:
            row["differences"].append("DUPLICATE_SOURCE")
    failed = sum(bool(row["differences"]) for row in rows)
    comparison = {"reports": rows, "matched": len(rows) - failed, "failed": failed,
                  "execution_identity": "NOT_ESTABLISHED"}
    if failed:
        return {"status": "REJECTED", "reason": "BRIEF_COMPARISON_FAILED", "comparison": comparison,
                "original_pending": expected["pending"], "write_authorized": False, "provider_requests": 0}
    return expected | {"comparison": comparison}


def _receipt(raw, status):
    return {"sha256": sha256(raw).hexdigest(), "bytes": len(raw), "status": status}


def _explain_replies(checked, candidates):
    """Only explain a selection when every byte belongs to a verified, distinct reader."""
    by_dossier = {}
    complete, sources = [], set()
    for row, member, hint in checked:
        if not row["differences"]:
            complete.append(row["position"])
            sources.add(row["source"])
        elif "ORIGINALS" in row["differences"] and isinstance(hint, str) and SHA256.fullmatch(hint):
            by_dossier.setdefault(hint, []).append((row["position"], member))
        else:
            return {}
    found = candidates(set(by_dossier))
    omissions = []
    for hint, members in by_dossier.items():
        positions, reports = zip(*members)
        match = _explain_mismatch(found.get(hint), reports)
        if not match:
            return {}
        gap, readers = match
        if sources.intersection(readers):
            return {}
        sources.update(readers)
        if len(positions) == len(checked):
            return {"possible_omission": gap}
        omissions.append(gap | {"positions": list(positions)})
    return {"mixed_scopes": {"complete": complete, "omissions": omissions}}


def compare_briefs(expected, files, *, save_to=None, candidates=None):
    if not 1 <= len(files) <= LIMIT:
        raise ValueError("BRIEF_COMPARISON_SIZE")
    checked = [_check(*item, expected) for item in files]
    result = _compare(expected, [row for row, _, _ in checked])
    reports = [member for _, member, _ in checked]
    if result["status"] == "REJECTED":
        if candidates is not None:
            result.update(_explain_replies(checked, candidates))
    elif save_to:
        raw = canonical({"schema": SCHEMA, "facts": expected, "reports": reports}) + b"\n"
        if len(raw) > MAX_COMPARISON_BYTES:
            raise ValueError("BRIEF_COMPARISON_TOO_LARGE")
        save_report(*save_to, raw)
        result["comparison_file"] = _receipt(raw, "SAVED")
    return result


def _reconstruct(item, expected):
    if not isinstance(item, dict) or set(item) != {"metadata", "sha256"}:
        raise ValueError("BRIEF_COMPARISON_MEMBER")
    meta, pin = item["metadata"], item["sha256"]
    if not isinstance(meta, dict) or meta.keys() & expected.keys():
        raise ValueError("BRIEF_COMPARISON_METADATA")
    raw = canonical(expected | meta) + b"\n"
    if len(raw) > MAX_BRIEF_BYTES or sha256(raw).hexdigest() != pin:
        raise ValueError("BRIEF_COMPARISON_MEMBER_DIGEST")
    row, _, _ = _check_bytes(raw, pin, expected)
    return row, raw


def _explain_mismatch(alternative, reports, *, facts=None):
    """The hint narrows the search. Rebuilding every pinned reply proves the content match."""
    if not alternative:
        return None
    partial, diagnostic = alternative
    if facts is not None and canonical(facts) != canonical(partial):
        return None
    try:
        rows = [_reconstruct(item, partial)[0] for item in reports]
    except (ValueError, RecursionError):
        return None
    if _compare(partial, rows)["comparison"]["failed"]:
        return None
    return diagnostic | {"replies": len(rows)}, {row["source"] for row in rows}


def verify_comparison(expected, file, *, recover=None, candidates=None):
    path, pin = file
    raw = read_report(Path(path), pin.lower(), maximum=MAX_COMPARISON_BYTES)
    try:
        data = strict(raw)
        if (not isinstance(data, dict) or set(data) != {"schema", "facts", "reports"}
                or data["schema"] != SCHEMA or canonical(data) + b"\n" != raw
                or not isinstance(data["reports"], list) or not 1 <= len(data["reports"]) <= LIMIT):
            raise ValueError
    except (ValueError, RecursionError) as error:
        raise ValueError("BRIEF_COMPARISON_INVALID") from error
    if canonical(data["facts"]) != canonical(expected):
        facts = data["facts"]
        hint = facts.get("dossier_sha256") if isinstance(facts, dict) else None
        if candidates is not None and isinstance(hint, str) and SHA256.fullmatch(hint):
            match = _explain_mismatch(candidates({hint}).get(hint), data["reports"], facts=facts)
            if match:
                gap, _ = match
                return {"status": "REJECTED", "reason": "BRIEF_COMPARISON_FACTS", "possible_omission": gap,
                        "original_pending": expected["pending"], "write_authorized": False, "provider_requests": 0}
        raise ValueError("BRIEF_COMPARISON_FACTS")
    members = [_reconstruct(item, expected) for item in data["reports"]]
    result = _compare(expected, [row for row, _ in members])
    if result["status"] == "REJECTED":
        return result
    result["comparison_file"] = _receipt(raw, "VERIFIED_BY_RECOMPUTATION")
    if recover:
        root, source, target = recover
        member = next((body for row, body in members if row["source"] == source), None)
        if member is None:
            raise ValueError("BRIEF_SOURCE_MISSING")
        save_report(root, target, member)
        result["recovered"] = _receipt(member, "SAVED") | {"source": source}
    return result


_FIELDS = {
    "FILE": ("文件不可读或指纹不符", "File or digest"),
    "FORMAT": ("文件格式", "Format"),
    "SOURCE": ("工具记录", "Tool record"),
    "DUPLICATE_SOURCE": ("同一来源重复计入", "Duplicate source"),
    "FIELDS": ("额外或缺失的字段", "Unexpected or missing fields"),
    "REQUEST": ("请求号或工具", "Request or tool"),
    "GROUP": ("整组处置或待办数", "Group status or counts"),
    "AUTHORITY": ("签发者、写权限或模型调用", "Issuer, authority or model use"),
    "ORIGINALS": ("原件或单笔档案", "Originals or dossier"),
    "READBACK": ("读回或证据顺序", "Readback or evidence order"),
    "RECEIPT": ("接手回执", "Handoff receipt"),
    "FINDING": ("单笔处置或下一步", "Finding or next step"),
}


def describe_comparison(comparison, locale):
    zh = locale == "zh-CN"
    for row in comparison["reports"]:
        fields = ", ".join(_FIELDS[field][0 if zh else 1] for field in row["differences"])
        outcome = fields or ("与原件重算一致" if zh else "Matches the originals")
        yield f"#{row['position']} · {row.get('source', '—')} · {outcome}"
    yield ("只核对结果内容，无法证明框架实际运行或签发者身份。" if zh else
           "Content check only. SDK execution and issuer identity are not established.")
