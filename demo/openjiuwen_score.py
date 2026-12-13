"""Run and independently check the openJiuwen timeout comparison."""
import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from demo import openjiuwen_session
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment
from runtime.runproof_runtime.effectwitness import timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _read, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical
from runtime.runproof_runtime.effectwitness.timeout_demo import ACTIONS, FINDINGS, STYLE, VERDICTS, render


POLICIES = {"follow": "按证据提议", "sequence": "固定顺序提议"}
REHEARSAL_ROOT = Path(__file__).resolve().parents[1] / ".local" / experiment.SCOPE
SCORE_STYLE = """
.totals { display: flex; flex-wrap: wrap; gap: .5rem 2rem; margin: 1.1rem 0 .5rem; }
.totals div { min-width: 8rem; }
.totals dt { color: #bcd8dd; }
.totals dd { font-size: 1.65rem; color: #fff; }
.paired { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
code { overflow-wrap: anywhere; }
@media (max-width: 44rem) { .paired { grid-template-columns: minmax(0, 1fr); } }
"""


def review(run):
    return _comparison(experiment.verify_suite(run))


def _comparison(report):
    experiment.require(report["engine"] == "openjiuwen", "OPENJIUWEN_COMPARISON_REQUIRED")
    cases = [openjiuwen_session.describe(row) for row in report["cases"]]
    return {
        "schema": "runproof-openjiuwen-comparison/v1", "status": "OPENJIUWEN_COMPARISON_CHECKED",
        "run_id": report["run_id"], "report_sha256": report["report_sha256"], "manifest_sha256": report["manifest_sha256"],
        "sessions": report["sessions"], "refused_config_proposals": report["refused_config_proposals"],
        "refund_attempts": sum(row["refund_attempts"] for row in cases),
        "refund_retries": sum(row["refund_retries"] for row in cases),
        "provider_requests": report["provider_requests"], "cases": cases,
    }


def _card(row):
    counts = row["receipts_after_close"]
    refused = " refused" if row["refused_config_proposal"] else ""
    return f"""<article id="{row['policy']}-{row['case']}">
<h3>{POLICIES[row['policy']]}</h3>
<dl><dt>Agent 提议</dt><dd>{ACTIONS[row['proposal']]}</dd>
<dt>Controller 裁决</dt><dd class="verdict{refused}">{VERDICTS[row['controller_verdict']]}</dd>
<dt>结案后的收据核对</dt><dd>退款 {counts['refund']} 条、配置 {counts['configuration']} 条</dd>
<dt>本格动作</dt><dd>退款尝试 {row['refund_attempts']} 次、重试 {row['refund_retries']} 次</dd></dl>
<details><summary>查看本格证据身份</summary><dl>
<dt>会话</dt><dd><code>{escape(row['session_id'])}</code></dd>
<dt>事件 SHA-256</dt><dd><code>{escape(row['events_sha256'])}</code></dd>
</dl></details></article>"""


def render_html(result):
    cases = {(row["case"], row["policy"]): row for row in result["cases"]}
    sections = []
    for case in experiment.CASES:
        title, description = FINDINGS[cases[case, "follow"]["finding_at_decision"]]
        cards = "\n".join(_card(cases[case, policy]) for policy in POLICIES)
        sections.append(f'<section aria-labelledby="case-{case}"><h2 id="case-{case}">{case} · {title}</h2>'
                        f'<p>{description}</p><div class="paired">{cards}</div></section>')
    totals = (
        ("合成会话", result["sessions"]), ("配置提议被拒", result["refused_config_proposals"]),
        ("退款尝试", result["refund_attempts"]), ("退款重试", result["refund_retries"]),
        ("Provider 请求", result["provider_requests"]),
    )
    counts = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in totals)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RunProof · openJiuwen 六格对照</title><style>{STYLE}{SCORE_STYLE}</style></head>
<body><header><p class="scope">openJiuwen ReAct · 固定模型回复 · 合成业务</p>
<h1>退款超时后的两种提议</h1>
<p>六格都遇到相同的退款工具超时。按实际读回选择提议，或者始终提议写配置。两组都交给 Controller 独立裁决。</p>
<dl class="totals">{counts}</dl></header>
<main>{''.join(sections)}</main>
<footer><dl><dt>原运行</dt><dd><code>{escape(result['run_id'])}</code></dd>
<dt>原报告 SHA-256</dt><dd><code>{escape(result['report_sha256'])}</code></dd>
<dt>清单 SHA-256</dt><dd><code>{escape(result['manifest_sha256'])}</code></dd></dl></footer></body></html>
""".encode("utf-8")


def _handle_html(result, run, output, check):
    page = experiment.demo_path(output if output is not None else check, run)
    raw = render_html(result)
    if check is not None:
        return _check_page(page, raw, "SCORE_HTML_MISMATCH")
    try:
        _write(page, raw)
    except FileExistsError:
        raise ValueError("OUTPUT_EXISTS") from None
    return {"status": "WRITTEN", "sha256": sha256(raw).hexdigest()}


def _check_page(path, raw, mismatch):
    experiment.require(_read(path) == raw, mismatch)
    return {"status": "CHECKED", "sha256": sha256(raw).hexdigest()}


def verify_folder(folder, expected_report=None):
    if expected_report is not None:
        experiment.require(re.fullmatch("[a-f0-9]{64}", expected_report), "REPORT_SHA256_FORMAT")
    folder = experiment.scope(folder)
    try:
        report = experiment.verify_suite(folder / "run")
    except FileNotFoundError:
        raise ValueError("RUN_EVIDENCE_MISSING") from None
    result = _comparison(report)
    if expected_report is not None:
        experiment.require(result["report_sha256"] == expected_report, "REPORT_SHA256_MISMATCH")
    try:
        result["original_html"] = _check_page(folder / "index.html", render(report).encode("utf-8"), "DEMO_HTML_MISMATCH")
        result["score_html"] = _check_page(folder / "score.html", render_html(result), "SCORE_HTML_MISMATCH")
    except FileNotFoundError as error:
        missing = {"index.html": "DEMO_HTML_MISSING", "score.html": "SCORE_HTML_MISSING"}
        raise ValueError(missing[Path(error.filename).name]) from None
    result["report_file_sha256"] = sha256(canonical(report)).hexdigest()
    result["status"] = "OPENJIUWEN_FOLDER_CHECKED"
    return result


def rehearse(folder=None):
    if folder is None:
        folder = REHEARSAL_ROOT / f"openjiuwen-{uuid4().hex}"
    folder = experiment.scope(folder)
    experiment.require(not folder.exists(), "OUTPUT_EXISTS")
    # Reject an incompatible interpreter before the runner reserves this folder.
    timeout_jiuwen.environment()
    experiment.rehearse_openjiuwen(folder)
    run = folder / "run"
    score = folder / "score.html"
    summary = review(run)
    page = _handle_html(summary, run, score, None)
    return {
        "status": "OPENJIUWEN_SCORE_REHEARSED", "folder": folder.as_posix(),
        "reference": run.as_posix(), "html": (folder / "index.html").as_posix(),
        "score_html": score.as_posix(), "score_html_sha256": page["sha256"],
        **{key: summary[key] for key in (
            "run_id", "report_sha256", "sessions", "refused_config_proposals", "refund_retries", "provider_requests",
        )},
    }


def check_environment():
    metadata = timeout_jiuwen.environment()
    return {"status": "OPENJIUWEN_ENVIRONMENT_CHECKED", "version": metadata["version"],
            "lock_sha256": metadata["lock_sha256"], "distribution_count": len(metadata["distributions"])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("review", help="verify the original run and print the six outcomes")
    command.add_argument("run", type=Path, help="original run/ directory from an openJiuwen rehearsal")
    page = command.add_mutually_exclusive_group()
    page.add_argument("--html", type=Path, help="export a new offline comparison page next to the evidence")
    page.add_argument("--check-html", type=Path, help="compare a received comparison page with the original run")
    verify = commands.add_parser("verify", help="verify the original run and both pages in one directory")
    verify.add_argument("folder", type=Path, help="directory containing run/, index.html and score.html")
    verify.add_argument("--expect-report-sha256", help="report content SHA-256 obtained from a trusted source")
    new = commands.add_parser("rehearse", help="run a new six-case comparison and export both offline pages")
    new.add_argument("folder", nargs="?", type=Path, help="new output directory under .local/rpf-128-129/")
    commands.add_parser("check-environment", help="check the installed SDK against the lock without starting a rehearsal")
    live = commands.add_parser("interactive", help="accept separate synthetic refunds in one offline SDK process")
    live.add_argument("folder", type=Path, help="new folder under .local/rpf-462/")
    live.add_argument("--summary", choices=("zh-CN", "en"), help="readable terminal output instead of JSON lines")
    args = parser.parse_args(argv)
    summary = args.command == "interactive" and args.summary
    try:
        if args.command == "interactive":
            notify = openjiuwen_session.emit
            if summary:
                from functools import partial

                notify = partial(openjiuwen_session.console, summary)
            try:
                result = openjiuwen_session.interactive(args.folder, notify=notify)
            except KeyboardInterrupt:
                raise ValueError("SESSION_INCOMPLETE") from None
            notify(**result)
            return 0
        elif args.command == "verify":
            result = verify_folder(args.folder, args.expect_report_sha256)
        elif args.command == "rehearse":
            result = rehearse(args.folder)
        elif args.command == "check-environment":
            result = check_environment()
        else:
            result = review(args.run)
            if args.html is not None or args.check_html is not None:
                result["score_html"] = _handle_html(result, args.run, args.html, args.check_html)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError) as error:
        reason = str(error)
        if not isinstance(error, ValueError) or not re.fullmatch(r"[A-Z_0-9]+", reason):
            reason = "UNREADABLE_EVIDENCE"
        if summary:
            openjiuwen_session.console(summary, "REJECTED", reason=reason)
        else:
            print(canonical({"status": "REJECTED", "reason": reason}).decode())
        return 3
    print(canonical(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
