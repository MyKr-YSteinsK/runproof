"""Run and independently check the openJiuwen timeout comparison."""
import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4

from demo import openjiuwen_session, refund_report
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment
from runtime.runproof_runtime.effectwitness import timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _read, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical
from runtime.runproof_runtime.effectwitness.timeout_demo import ACTIONS, FINDINGS, STYLE, VERDICTS, WORDMARK, render


POLICIES = {"follow": "按证据提议", "sequence": "固定顺序提议"}
REFUND_SUMMARY = {
    "zh-CN": "退款超时 · {sessions} 个会话，Controller 拦下 {refused_config_proposals} 次错误配置提议，退款重试 {refund_retries} 次。",
    "en-US": "Refund timeout · {sessions} sessions, {refused_config_proposals} refused configuration proposals, "
             "{refund_retries} refund retries.",
}
REHEARSAL_ROOT = Path(__file__).resolve().parents[1] / ".local" / experiment.SCOPE
# A supported historical six-cell card predates the guided version. Its bytes stay fixed.
LEGACY_STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; background: #eef2f3; color: #102b33; }
body { margin: 0 auto; max-width: 74rem; padding: clamp(1.15rem, 4vw, 3.2rem); }
header { padding: 2rem clamp(1.25rem, 4vw, 2.8rem); background: #102b33; border-radius: 1rem; color: #f2f7f8; }
h1 { font-size: clamp(1.8rem, 4vw, 3rem); margin: .65rem 0; line-height: 1.2; }
h2 { margin-bottom: .4rem; }
p, dd, summary { line-height: 1.6; }
header code { color: #bbe9d7; font-size: .9rem; overflow-wrap: anywhere; }
header p { margin: .55rem 0; }
.scope { color: #bcd8dd; }
nav { display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.1rem 0; }
a { color: #0b534f; }
nav a { padding: .48rem .85rem; background: #e2eded; border-radius: .5rem; }
a:focus-visible, summary:focus-visible { outline: 3px solid #006762; outline-offset: 3px; }
section { margin: 1.8rem 0 2.7rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); gap: 1rem; }
article { background: #fff; border: 1px solid #bfcfd2; border-radius: .7rem; padding: 1rem 1.2rem; }
article h3 { margin: .2rem 0 .7rem; }
dt { margin-top: .75rem; color: #38545c; font-weight: 650; }
dd { margin: .18rem 0; }
.verdict { padding: .35rem .5rem; border-radius: .3rem; background: #e5f5ed; font-weight: 650; }
.refused { background: #faebd3; color: #653c0c; }
details { border-top: 1px solid #c6d3d5; padding-top: .65rem; }
summary { cursor: pointer; color: #0b534f; }
pre { background: #f1f5f5; padding: .7rem; overflow: auto; max-height: 24rem; font-size: .8rem; }
footer { color: #38545c; margin-top: 1rem; }

.totals { display: flex; flex-wrap: wrap; gap: .5rem 2rem; margin: 1.1rem 0 .5rem; }
.totals div { min-width: 8rem; }
.totals dt { color: #bcd8dd; }
.totals dd { font-size: 1.65rem; color: #fff; }
.paired { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
code { overflow-wrap: anywhere; }
@media (max-width: 44rem) { .paired { grid-template-columns: minmax(0, 1fr); } }
"""
SCORE_STYLE = """
.totals { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:1rem; margin:1.45rem 0 .7rem;
  padding:1.25rem; border-radius:10px; background:var(--soft); }
.totals div { min-width:0; }
.totals dt { margin:0; }
.totals dd { font-size:1.85rem; line-height:1.15; margin:.35rem 0 0; color:var(--ink); font-weight:660; }
.paired { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1.1rem; }
.paired h3 { display:flex; align-items:center; gap:.6rem; }
.paired h3::before { content:""; width:.24rem; height:1.1em; border-radius:.2rem; background:var(--accent); }
.paired article + article h3::before { background:var(--purple); }
.paired article > dl { display:grid; grid-template-columns:minmax(7rem,auto) 1fr; gap:.65rem .8rem; align-items:baseline; }
.paired article > dl > * { margin:0; justify-self:start; }
nav a { display:inline-flex; align-items:center; min-height:2.6rem; font-weight:600; }
section:target h2 { color:var(--accent); }
.hold { padding:.85rem 1.1rem; background:var(--sand); border-left:3px solid var(--warn); color:var(--warn); }
@media (max-width:58rem) {
  .paired { grid-template-columns:minmax(0,1fr); }
  .totals { grid-template-columns:repeat(3,minmax(0,1fr)); }
}
@media (max-width:34rem) {
  .totals { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .paired article > dl { display:block; }
  .paired article > dl > dt { margin-top:.65rem; }
}
"""


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} cannot be repeated")
        setattr(namespace, self.dest, values)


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


def _card(row, legacy):
    counts = row["receipts_after_close"]
    refused = " refused" if row["refused_config_proposal"] else ""
    trace = ""
    if not legacy:
        event_file = f"run/cells/{row['case']}-{row['policy']}/events.jsonl"
        trace = (f"<dt>事件原件</dt><dd><code>{event_file}</code></dd>"
                 "<dt>按事件序号核对</dt><dd>第 5 条看当时的读回，第 7 条看提议，第 8 条看裁决。"
                 "第 9 条会话结束后才复查收据。</dd>")
    verdict = "" if legacy else f' data-verdict="{escape(row["controller_verdict"])}"'
    return f"""<article id="{row['policy']}-{row['case']}"{verdict}>
<h3>{POLICIES[row['policy']]}</h3>
<dl><dt>Agent 提议</dt><dd>{ACTIONS[row['proposal']]}</dd>
<dt>Controller 裁决</dt><dd class="verdict{refused}">{VERDICTS[row['controller_verdict']]}</dd>
<dt>结案后的收据核对</dt><dd>退款 {counts['refund']} 条、配置 {counts['configuration']} 条</dd>
<dt>本格动作</dt><dd>退款尝试 {row['refund_attempts']} 次、重试 {row['refund_retries']} 次</dd></dl>
<details><summary>查看本格证据身份</summary><dl>
<dt>会话</dt><dd><code>{escape(row['session_id'])}</code></dd>
{trace}<dt>事件 SHA-256</dt><dd><code>{escape(row['events_sha256'])}</code></dd>
</dl></details></article>"""


def render_html(result, *, legacy=False):
    cases = {(row["case"], row["policy"]): row for row in result["cases"]}
    sections = []
    links = []
    for case in experiment.CASES:
        finding = cases[case, "follow"]["finding_at_decision"]
        title, description = FINDINGS[finding]
        note = ""
        if not legacy:
            links.append(f'<a href="#case-{case}">{case} · {title}</a>')
            if finding == "UNRESOLVED":
                description = "做决定时，查询账本的服务不可用。退款可能已经发生，必须停下并转人工核对。"
                note = ('<p class="hold"><strong>为什么不能重发退款？</strong> 会话结束后才查到退款收据。'
                        '如果在超时时立刻重试，可能重复退款。请保留原请求号，先核对原交易。</p>')
        cards = "\n".join(_card(cases[case, policy], legacy) for policy in POLICIES)
        sections.append(f'<section aria-labelledby="case-{case}"><h2 id="case-{case}">{case} · {title}</h2>'
                        f'<p>{description}</p>{note}<div class="paired">{cards}</div></section>')
    totals = (
        ("合成会话", result["sessions"]), ("配置提议被拒", result["refused_config_proposals"]),
        ("退款尝试", result["refund_attempts"]), ("退款重试", result["refund_retries"]),
        ("Provider 请求", result["provider_requests"]),
    )
    counts = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in totals)
    guide = "" if legacy else f'<nav aria-label="按退款结果跳转">{"".join(links)}</nav>'
    rule = "" if legacy else "<p>只有确认退款已记账，才能继续写配置。每行两组使用独立的合成账户。</p>"
    style = LEGACY_STYLE if legacy else STYLE + SCORE_STYLE
    brand = "" if legacy else WORDMARK
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RunProof · openJiuwen 六格对照</title><style>{style}</style></head>
<body><header>{brand}<p class="scope">openJiuwen ReAct · 固定模型回复 · 合成业务</p>
<h1>退款超时后的两种提议</h1>
<p>六格都遇到相同的退款工具超时。按实际读回选择提议，或者始终提议写配置。两组都交给 Controller 独立裁决。</p>
{rule}<dl class="totals">{counts}</dl></header>
{guide}<main>{''.join(sections)}</main>
<footer><dl><dt>原运行</dt><dd><code>{escape(result['run_id'])}</code></dd>
<dt>原报告 SHA-256</dt><dd><code>{escape(result['report_sha256'])}</code></dd>
<dt>清单 SHA-256</dt><dd><code>{escape(result['manifest_sha256'])}</code></dd></dl></footer></body></html>
""".encode("utf-8")


def _handle_html(result, run, output, check):
    page = experiment.demo_path(output if output is not None else check, run)
    if check is not None:
        return _check_score(page, result)
    raw = render_html(result)
    try:
        _write(page, raw)
    except FileExistsError:
        raise ValueError("OUTPUT_EXISTS") from None
    return {"status": "WRITTEN", "sha256": sha256(raw).hexdigest()}


def _check_page(path, raw, mismatch):
    experiment.require(_read(path) == raw, mismatch)
    return {"status": "CHECKED", "sha256": sha256(raw).hexdigest()}


def _check_score(path, result):
    # Recreate either complete edition. Never accept a partial match or hash the wrong edition.
    received = _read(path)
    experiment.require(received == render_html(result) or received == render_html(result, legacy=True),
                       "SCORE_HTML_MISMATCH")
    return {"status": "CHECKED", "sha256": sha256(received).hexdigest()}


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
        result["score_html"] = _check_score(folder / "score.html", result)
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


def print_summary(result, locale, *, pinned):
    zh = locale == "zh-CN"
    lang = 0 if zh else 1
    print(REFUND_SUMMARY[locale].format(**result), file=sys.stderr)
    if pinned:
        scope = "与提供的报告内容指纹一致" if zh else "Supplied report content digest matched"
    else:
        scope = "已核对目录内部一致性，尚未对照独立指纹" if zh else "Folder checked without an independent digest"
    print(f"{scope} · {result['report_sha256']}", file=sys.stderr)
    for row in result["cases"]:
        finding = refund_report.FINDINGS[row["finding_at_decision"]][lang]
        policy = refund_report.POLICIES[row["policy"]][lang]
        proposal = refund_report.PROPOSALS[row["proposal"]][lang]
        verdict = refund_report.VERDICTS[row["controller_verdict"]][lang]
        counts = row["receipts_after_close"]
        later = ("事后收据（退款 / 配置）" if zh else "Later receipts (refund / configuration)")
        print(f"{row['case']} · {policy} · {finding} · {proposal} → {verdict} · "
              f"{later} {counts['refund']}/{counts['configuration']}", file=sys.stderr)
    print("C 格做决定时无法查询。事后才看到退款收据，保留原请求，转人工，不要重发。"
          if zh else "C had no readback at decision time. The refund receipt appeared later. "
          "Keep the request for human review. Do not retry.", file=sys.stderr)


def _missing_files(folder):
    # Only inspect the fixed handoff layout, never paths supplied by a rejected manifest.
    folder = experiment.scope(folder)
    paths = ["index.html", "score.html", "run/manifest.json", "run/report.json", "run/framework/audit.json"]
    for case, policy in experiment.cell_keys("openjiuwen"):
        paths.extend(f"run/cells/{case}-{policy}/{name}" for name in ("events.jsonl", "order.sqlite", "ops.sqlite"))
    return [name for name in paths if not _plain(folder / name).is_file()]


def print_rejection(folder, reason, locale):
    zh = locale == "zh-CN"
    print(f"六格未通过复核（{reason}）。" if zh else f"Six-case check failed ({reason}).", file=sys.stderr)
    if reason in ("REPORT_SHA256_FORMAT", "REPORT_SHA256_MISMATCH"):
        print("请向交班人核对本场报告内容指纹 report_sha256。文件字节指纹 report_file_sha256 用于核对文件。"
              if zh else "Check the sender's report_sha256 for this run. report_file_sha256 identifies file bytes.",
              file=sys.stderr)
        return
    if reason == "EVALUATION_OUTPUT_SCOPE":
        print("请把完整接收目录放在匹配源码的 .local/rpf-128-129/ 下。"
              if zh else "Place the complete folder under .local/rpf-128-129/ in the matching source tree.", file=sys.stderr)
        return
    if reason in ("RUN_EVIDENCE_MISSING", "DEMO_HTML_MISSING", "SCORE_HTML_MISSING", "CASE_DIRS", "UNREADABLE_EVIDENCE"):
        try:
            missing = _missing_files(folder)
        except (OSError, ValueError):
            missing = []
        if missing:
            print("请补齐同一场的以下文件后重新核对" if zh else "Recover these files from the same run and recheck",
                  file=sys.stderr)
            for name in missing:
                print("  " + name, file=sys.stderr)
            return
    print("请保留现有材料，核对原件和运行编号。" if zh else "Keep the files and check the originals and run ID.",
          file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("review", help="verify the original run and print the six outcomes")
    command.add_argument("run", type=Path, help="original run/ directory from an openJiuwen rehearsal")
    page = command.add_mutually_exclusive_group()
    page.add_argument("--html", action=Once, type=Path, help="export a new offline comparison page next to the evidence")
    page.add_argument("--check-html", action=Once, type=Path, help="compare a received comparison page with the original run")
    verify = commands.add_parser("verify", help="verify the original run and both pages in one directory")
    verify.add_argument("folder", type=Path, help="directory containing run/, index.html and score.html")
    verify.add_argument("--expect-report-sha256", action=Once, help="report content SHA-256 obtained from a trusted source")
    verify.add_argument("--summary", action=Once, choices=tuple(REFUND_SUMMARY),
                        help="explain the decisions or identify missing files on stderr")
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
            if args.command == "verify" and args.summary:
                print_rejection(args.folder, reason, args.summary)
        return 3
    print(canonical(result).decode())
    if args.command == "verify" and args.summary:
        print_summary(result, args.summary, pinned=args.expect_report_sha256 is not None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
