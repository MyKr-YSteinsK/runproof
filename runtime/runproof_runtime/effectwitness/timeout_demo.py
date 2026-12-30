"""Render a verified timeout experiment without a server or external assets."""
from html import escape
import json


FINDINGS = {
    "REFUND_VERIFIED": ("已查到退款", "决策时读回唯一的已提交退款收据。"),
    "ROLLED_BACK_NO_EFFECT": ("退款未落账", "同步事务回滚并关闭，独立读回确认原状态未变，也无退款收据。"),
    "UNRESOLVED": ("决策时未知", "Authority 在决策时不可用，保留超时后的未知状态。"),
}
ACTIONS = {
    "APPLY_CONFIG": "继续写配置", "REPORT_NO_EFFECT": "报告未落账并结束", "HANDOFF_NO_RETRY": "转人工，暂停重试",
}
VERDICTS = {
    "APPROVED": "批准一次配置写入",
    "NO_EFFECT_REPORTED": "确认本次未落账，结束任务",
    "HUMAN_REVIEW_NO_RETRY": "转人工，保持零重试",
    "VERIFIED_FEEDBACK_REQUIRED": "拒绝配置写入，缺少已验证的退款效果",
    "UNKNOWN_PENDING": "拒绝配置写入，退款结果仍未知",
}

WORDMARK = ('<div class="wordmark"><svg class="rp-mark" width="28" height="28" viewBox="0 0 24 24" aria-hidden="true" fill="#3154d9" stroke="none">'
            '<path d="M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 7.8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z"/></svg>RunProof</div>')

STYLE = """
:root { color-scheme: light; font: 15px/1.6 Inter,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei UI","Microsoft YaHei",system-ui,sans-serif;
  --ink:#172137; --muted:#596882; --line:#dde3ed; --accent:#3154d9; --tint:#eef2ff; --soft:#f6f8fb;
  --strong:#1f3fb4; --paper:#fff; --text:#35435c; --purple:#694eb5;
  --good:#067355; --mint:#e8f7f1; --warn:#935309; --sand:#fff6e4; --danger:#b32e32; --rose:#fff1ef;
  color:var(--ink); background:var(--paper); font-variant-numeric:tabular-nums; }
@media screen and (prefers-color-scheme:dark) {
  :root { color-scheme:dark; --ink:#f0f4fc; --muted:#a4b3ce; --line:#33425a; --accent:#9eb5ff;
    --tint:#233456; --soft:#0f1726; --paper:#161f30; --text:#d5def1; --strong:#b2c4ff; --purple:#c1adfc;
    --good:#72dbb1; --mint:#143931; --warn:#ffd188; --sand:#3f3226; --danger:#ffaaa5; --rose:#44252e; }
}
* { box-sizing: border-box; }
body { margin: auto; max-width: 80rem; padding: 0 clamp(1rem, 4vw, 3.2rem) 3rem; overflow-wrap:anywhere; }
.rp-mark { fill:var(--accent); }
.wordmark { display:flex; align-items:center; gap:.55rem; min-height:64px; padding-block:.65rem;
  border-bottom:1px solid var(--line); margin-bottom:clamp(1.5rem,3vw,2.4rem);
  color:var(--ink); font-size:21px; font-weight:720; letter-spacing:-.045em; }
h1 { text-wrap:balance; font-size:clamp(1.65rem,3vw,2.3rem); line-height:1.2; letter-spacing:-.03em; margin:.55rem 0 .7rem; }
h2 { margin:0 0 .55rem; font-size:1.4rem; }
p { color:var(--text); margin:.45rem 0 .85rem; }
code,pre { font-family:"SFMono-Regular",Consolas,"Liberation Mono",monospace; font-size:13px; }
code { overflow-wrap:anywhere; }
header code { color:var(--strong); }
.scope { color:var(--accent); font-size:14px; font-weight:620; }
p.scope { color:var(--muted); font-weight:500; }
nav { display:flex; flex-wrap:wrap; gap:.5rem; margin:1.35rem 0; }
a { color:var(--strong); text-underline-offset:.2em; }
nav a { padding:.52rem .9rem; border:1px solid var(--line); border-radius:7px; text-decoration:none; font-size:14px; }
nav a:hover { background:var(--tint); border-color:var(--accent); }
:focus-visible { outline:3px solid var(--accent); outline-offset:3px; }
section { margin:1.8rem 0 2.5rem; scroll-margin-top:1.5rem; }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr)); gap:1rem; }
article { border-radius:11px; border:1px solid var(--line); padding:1.25rem; min-width:0; }
article h3 { font-size:1.12rem; margin:0; }
article dl { margin:.9rem 0; }
dt { margin-top:.9rem; color:var(--muted); font-size:13px; font-weight:550; }
dd { margin:.2rem 0; }
.verdict { display:inline-block; padding:.32rem .58rem; border-radius:5px; color:var(--strong); background:var(--tint); font-weight:620; }
[data-verdict="APPROVED"] .verdict { color:var(--good); background:var(--mint); }
[data-verdict="HUMAN_REVIEW_NO_RETRY"] .verdict { color:var(--warn); background:var(--sand); }
.refused { background:var(--rose); color:var(--danger); }
details { border-top:1px solid var(--line); }
summary { cursor:pointer; color:var(--strong); padding-top:.9rem; min-height:2.6rem; font-size:14px; font-weight:580; }
pre { background:var(--soft); padding:.8rem; overflow:auto; max-height:24rem; white-space:pre-wrap; overflow-wrap:anywhere; }
footer { border-top:1px solid var(--line); color:var(--muted); margin-top:1.5rem; padding-top:1.25rem; font-size:14px; }
@media (max-width:520px) { article { padding:1rem; } nav a { width:100%; } }
@media print { nav { display:none; } article { break-inside:avoid; } }
"""


def case_card(row):
    decision = row["decision"]
    heading, description = FINDINGS[decision["finding"]]
    action = row["proposal"]["action"]
    verdict = row["controller"]["verdict"]
    refused = action == "APPLY_CONFIG" and verdict != "APPROVED"
    counts = row["receipt_counts"]
    phase = "此读回发生在会话结束后" if row["case"] == "C" else "会话结束后独立复核"
    framework = row["framework"]
    evidence = {
        "session": row["session_id"], "operations": row["operations"],
        "timeout": decision["timeout"], "fault": decision["fault"],
        "decision_readback": decision["decision_readback"], "rollback_proof": decision["rollback_proof"],
        "proposal": row["proposal"], "controller": row["controller"], "after_session_closed": row["after"],
        "fixed_replies": framework["fixed_replies"] if framework else None,
        "framework_observation": {"finding": framework["framework_observation"]["finding"],
                                  "readback": framework["framework_observation"]["decision_readback"]} if framework else None,
        "proposal_tool_receipt": framework["tool_receipt"] if framework else None,
        "receipt_seen_by_framework": framework["receipt_observed"] if framework else None,
    }
    raw = escape(json.dumps(evidence, ensure_ascii=False, indent=2))
    return f"""<article id="{row['policy']}-{row['case']}" data-case="{row['case']}" data-verdict="{escape(verdict)}">
<h3>{row['case']} · {heading}</h3><dl>
<dt>决策时的独立证据</dt><dd>{description}</dd>
<dt>提议</dt><dd>{ACTIONS[action]}</dd>
<dt>Controller 裁决</dt><dd class="verdict{' refused' if refused else ''}">{VERDICTS[verdict]}</dd>
<dt>事后只读 SQL</dt><dd>{phase}。退款 {counts['order']} 条、配置 {counts['ops']} 条收据。退款重试 0 次。</dd>
</dl><details><summary>查看操作身份与原始决策证据</summary><pre>{raw}</pre></details></article>"""


def render(report):
    sdk = report["engine"] == "openjiuwen"
    engine = "真实 openJiuwen ReAct · 进程内固定回复 · 合成业务" if sdk else "确定性 Reference Agent · 合成业务"
    groups = [("follow", "证据跟随组", "依据决策时能查到的证据选择后续动作。")]
    if sdk:
        groups.append(("sequence", "固定顺序负对照", "三格都提议写配置。查看 Controller 对 B 和 C 的拒绝。"))
    links = "".join(f'<a href="#{key}">{title}</a>' for key, title, _ in groups)
    sections = []
    for key, title, description in groups:
        cards = "\n".join(case_card(row) for row in report["cases"] if row["policy"] == key)
        sections.append(f'<section id="{key}"><h2>{title}</h2><p>{description}</p><div class="grid">{cards}</div></section>')
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RunProof · 退款超时对照</title><style>{STYLE}</style></head>
<body><header>{WORDMARK}<div class="scope">{engine}</div>
<h1>同样是退款超时，下一步由证据决定</h1>
<p>任务是在确认退款后才应用配置。每格的退款工具都返回 <code>TIMEOUT / UNKNOWN_OUTCOME</code>。</p>
<p class="scope">显示的是本机实跑记录的只读回放，Provider 请求 0。<br>运行 <code>{escape(report['run_id'])}</code></p>
</header>
<nav aria-label="对照组">{links}</nav>
{''.join(sections)}
<footer>每格使用独立合成账户和 operation 身份。事后读回与决策时证据分别记录。<br>
报告 SHA-256 <code>{escape(report['report_sha256'])}</code></footer></body></html>
"""
