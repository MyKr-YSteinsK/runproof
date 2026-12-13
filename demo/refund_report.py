"""Produce a self-contained, deterministic reading copy of an independently checked session."""
from hashlib import sha256
from html import escape
from pathlib import Path
import stat
from string import Template

from runtime.runproof_runtime.effectwitness.policy_evaluation import _scoped, _write
from runtime.runproof_runtime.effectwitness.timeout_experiment import require

# Each label describes the decision cut, never the later, closed-session snapshot.
FINDINGS = {
    "UNRESOLVED": ("当时查不到", "Unavailable"),
    "REFUND_VERIFIED": ("已查到退款收据", "Receipt found"),
    "ROLLED_BACK_NO_EFFECT": ("已确认回滚", "Rollback verified"),
}
PROPOSALS = {
    "APPLY_CONFIG": ("继续写配置", "Apply configuration"),
    "HANDOFF_NO_RETRY": ("停写并转人工", "Hold for review"),
    "REPORT_NO_EFFECT": ("报告未落账", "Report no effect"),
}
VERDICTS = {
    "APPROVED": ("批准一次配置写入", "One update allowed"),
    "NO_EFFECT_REPORTED": ("未落账，结束", "Closed without effect"),
    "HUMAN_REVIEW_NO_RETRY": ("转人工，禁止重试", "Hold for review"),
    "VERIFIED_FEEDBACK_REQUIRED": ("拦截配置，退款已回滚", "Blocked after rollback"),
    "UNKNOWN_PENDING": ("拦截配置，转人工", "Blocked, review required"),
}
POLICIES = {"follow": ("按证据提议", "Evidence first"), "sequence": ("固定顺序提议", "Fixed sequence")}


def both(zh, en):
    return f'<span lang="zh-CN">{escape(zh)}</span><span lang="en">{escape(en)}</span>'


def _turn(row):
    number = row["turn"]
    finding = row["finding_at_decision"]
    held = finding == "UNRESOLVED"
    blocked = row["refused_config_proposal"]
    approved = row["controller_verdict"] == "APPROVED"
    labels = " ".join(key for key, include in (("hold", held), ("block", blocked), ("allow", approved)) if include)
    tone = "amber" if held else "red" if blocked else "jade" if approved else "slate"
    receipts = row["receipts_after_close"]
    refund, config = receipts["refund"], receipts["configuration"]
    duration = row["end_ms"] - row["start_ms"]
    note = both("做决定时没有读到结果。后来看到退款收据，仍不能重发原退款。",
                "The receipt appeared in the later check. No refund retry was authorized.") if held else ""
    return f"""<details class="turn" id="turn-{number}" data-groups="{labels}">
<summary><b class="ordinal">{number:02d}</b>
<div>{both(*FINDINGS[finding])}<small>{both(*POLICIES[row['policy']])}</small></div>
<div class="proposal"><span class="mobile">{both("Agent 提议 · ", "Proposal · ")}</span>{both(*PROPOSALS[row['proposal']])}</div>
<div><strong class="{tone}">{both(*VERDICTS[row['controller_verdict']])}</strong></div>
<div class="receipts"><span class="mobile">{both("事后收据 · ", "Later · ")}</span>{both(f'退款 {refund} · 配置 {config}', f'Refund {refund} · Config {config}')}</div>
<span class="arrow" aria-hidden="true"></span></summary>
<section class="proof">{note}
<dl><dt>{both("会话", "Session")}</dt><dd><code>{escape(row['session_id'])}</code></dd>
<dt>{both("事件原件", "Event log")}</dt><dd><code>turns/{number:02d}/events.jsonl</code></dd>
<dt>SHA-256</dt><dd><code>{escape(row['events_sha256'])}</code></dd>
<dt>{both("本笔用时", "Duration")}</dt><dd>{duration} ms</dd></dl></section></details>"""


def render(report):
    cases = report["cases"]
    manual = set(report["manual_review"])
    refused = set(report["refused"])
    approved = sum(c["controller_verdict"] == "APPROVED" for c in cases)
    seconds = report["start_span_ms"] // 1000
    overlap = len(manual & refused)
    template = Template(Path(__file__).with_suffix(".html").read_text(encoding="utf-8"))
    return template.substitute(
        total=len(cases), held=len(manual), blocked=len(refused), approved=approved,
        retries=report["refund_retries"], overlap=overlap,
        minutes=seconds // 60, seconds=f"{seconds % 60:02d}", run_id=escape(report["run_id"]),
        pin=escape(report["manifest_sha256"]), rows="\n".join(_turn(r) for r in cases),
    ).encode("utf-8")


def handle(report, source, path, *, check):
    page = _scoped(path, "rpf-462", "rpf-463", "rpf-464")
    require(page.suffix == ".html" and not page.is_relative_to(source.resolve()), "REFUND_PAGE_SCOPE")
    expected = render(report)
    if check:
        require(page.is_file() and stat.S_ISREG(page.stat().st_mode), "REFUND_PAGE_MISSING")
        with page.open("rb") as handle:
            require(handle.read(len(expected) + 1) == expected, "REFUND_PAGE_MISMATCH")
    else:
        require(not page.exists(), "OUTPUT_EXISTS")
        _write(page, expected)
    return {"status": "VERIFIED_BY_RECOMPUTATION" if check else "PAGE_SAVED",
            "bytes": len(expected), "sha256": sha256(expected).hexdigest()}
