"""Render a deterministic, offline decision review from two checked scenarios."""

from hashlib import sha256
from html import escape
import os
from pathlib import Path

from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _read, _write
from runtime.runproof_runtime.effectwitness.timeout_demo import ACTIONS, FINDINGS, VERDICTS

LOCAL = Path(__file__).resolve().parents[1] / ".local"
DECISIONS = {
    "REFUND_VERIFIED": "continue", "ROLLED_BACK_NO_EFFECT": "close", "UNRESOLVED": "hold",
    "CONFIRMED_COMMITTED": "continue", "CONFIRMED_ROLLED_BACK": "close", "NEEDS_REVIEW": "hold",
}
CONFIG = {
    "CONFIRMED_COMMITTED": ("原请求有匹配的提交回执，原历史版本和保存意图一致。", "确认原保存生效，不再发送同一笔保存。"),
    "CONFIRMED_ROLLED_BACK": ("同一事务已回滚，原状态未变，原历史与回执均为空。", "本次保存未生效，结束调查。另一次写入须单独批准。"),
    "NEEDS_REVIEW": ("没有足够的可核验读回。", "保留原请求，暂停写入，向数据持有人索取可信只读快照。"),
}


def _proof(entries):
    rows = "".join(f"<dt>{label}</dt><dd><code>{escape(str(value))}</code></dd>"
                   for label, value in entries if value is not None)
    return f"<details><summary>追查证据来源</summary><dl>{rows}</dl></details>"


def _refund(case, pair):
    follow, fixed = pair
    detail = []
    for row, name in zip(pair, ("依读回提议", "固定顺序提议"), strict=True):
        counts = row["receipts_after_close"]
        flag = ' class="refused"' if row["refused_config_proposal"] else ""
        detail.append(f"""<article{flag}><h3>{name}</h3><p>提议 · {ACTIONS[row['proposal']]}</p>
<strong>{VERDICTS[row['controller_verdict']]}</strong>
<p>关场后 · 退款收据 {counts['refund']} 条，配置收据 {counts['configuration']} 条</p>
<p>退款尝试 {row['refund_attempts']} 次，重试 {row['refund_retries']} 次</p>
{_proof([("会话", row["session_id"]), ("事件 SHA-256", row["events_sha256"])])}</article>""")
    finding = follow["finding_at_decision"]
    if fixed["finding_at_decision"] != finding:
        raise ValueError("REPLAY_FINDING_MISMATCH")
    timing = ("关场后查到的退款收据，在决定下一步时还看不到。不能用后来才知道的事实批准当时的写入。"
              if finding == "UNRESOLVED" else FINDINGS[finding][1])
    decision = DECISIONS[finding]
    observation = {
        "REFUND_VERIFIED": "按原请求查到一条已提交的退款收据。",
        "ROLLED_BACK_NO_EFFECT": "原事务已结束并回滚，余额未变，查不到退款收据。",
        "UNRESOLVED": "查询退款结果的服务暂时不可用，无法确认钱是否已经退回。",
    }[finding]
    return f"""<section data-answer="{decision}" data-kind="refund"><h2>退款工具超时 · {case}</h2>
<p>这笔订单只有在确认退款后，才允许继续更新配置。</p><p class="observation">{observation}</p>
<details class="reveal"><summary>查看裁决与关场收据</summary><p>{timing}</p>
<div class="pair">{''.join(detail)}</div></details></section>"""


def _save(row, number):
    basis, action = CONFIG[row["status"]]
    proof = _proof([("原请求", row["requestNumber"]), ("目标 SHA-256", row["targetSha256"]),
                    ("意图 SHA-256", row["intentSha256"]), ("交接 SHA-256", row["handoffSha256"]),
                    ("快照 SHA-256", row["snapshotSha256"])])
    current = row["currentVersion"] if row["currentVersion"] is not None else "未知"
    decision = DECISIONS[row["status"]]
    return f"""<section data-answer="{decision}" data-kind="config"><h2>配置保存 · {number}</h2>
<p class="observation">{basis}</p>
<details class="reveal"><summary>查看处置和版本</summary><article><h3>{action}</h3>
<p>{escape(row['backend'])} · 保存前版本 {row['beforeVersion']}，快照时版本 {current}</p>
<code>{escape(row['reason'])}</code>{proof}</article></details></section>"""


def render(result):
    refund, config = result["openjiuwen"], result["configcenter"]
    cases = {(row["case"], row["policy"]): row for row in refund["cases"]}
    cards = [_refund(key, (cases[key, "follow"], cases[key, "sequence"])) for key in ("A", "B", "C")]
    cards.extend(_save(row, i) for i, row in enumerate(config["cases"], 1))
    source = _proof([("openJiuwen 运行", refund["run_id"]), ("退款报告内容 SHA-256", refund["report_sha256"]),
                     ("配置索引 SHA-256", config["comparison_sha256"])])
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    totals = (f"六次合成退款运行中，独立控制器拦下 {refund['refused_config_proposals']} 次配置提议，"
              f"退款重试 {refund['refund_retries']} 次。")
    return (template.replace("<!--source-->", source).replace("<!--cards-->", "".join(cards))
            .replace("<!--totals-->", totals).encode("utf-8"))


def handle(result, path, roots, *, check):
    path = Path(os.path.abspath(path))
    if (not path.is_relative_to(LOCAL) or path.suffix != ".html" or path.is_reserved() or ":" in path.name
            or any(path.is_relative_to(Path(os.path.abspath(source))) for source in roots)):
        raise ValueError("REPLAY_PATH_SCOPE")
    _plain(path)
    raw = render(result)
    if len(raw) > 65536:
        raise ValueError("REPLAY_TOO_LARGE")
    if check:
        if _read(path) != raw:
            raise ValueError("REPLAY_CONTENT_MISMATCH")
    else:
        try:
            _write(path, raw)
        except FileExistsError:
            raise ValueError("OUTPUT_EXISTS") from None
    return {"status": "VERIFIED_BY_RECOMPUTATION" if check else "WRITTEN",
            "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}
