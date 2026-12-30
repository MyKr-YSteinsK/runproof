"""Build a local, offline review package from two verified synthetic scenarios."""

import argparse
from hashlib import sha256
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from demo.config_save_comparison import CASES as CONFIG_CASES
from demo.openjiuwen_score import POLICIES
from integrations.config_center.save_evidence import SUMMARY as CONFIG_SUMMARY
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.timeout_demo import ACTIONS, FINDINGS, STYLE, VERDICTS, WORDMARK
from runtime.runproof_runtime.effectwitness.timeout_experiment import CASES as REFUND_CASES


ROOT = Path(__file__).resolve().parents[1]
PRACTICE = "web/src/features/effectwitness/seriesPractice.json"
PRACTICE_SHA256 = "e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d"
PRACTICE_COMMAND = (f"& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit {PRACTICE} "
                    f"{PRACTICE_SHA256} --assess-loss --summary zh-CN")
PRACTICE_COMPARISONS = (
    ("inspect_config_save:BANNER-72", "web/src/features/effectwitness/seriesBanner.json",
     "2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43"),
    ("inspect_config_save:CHECKOUT-71", "web/src/features/effectwitness/seriesCheckout.json",
     "00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2"),
)
PARTIAL_COMPARISONS = (
    ("inspect_config_save:BANNER-72", "web/src/features/effectwitness/seriesPartialBanner.json",
     "a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c"),
    ("inspect_config_save:CHECKOUT-71", "web/src/features/effectwitness/seriesPartialCheckout.json",
     "c32e995290f79a81b41315d38f14bc9b947ddbbe23cf8458f28a4a58af82cec4"),
)


def _reply_commands(samples):
    return tuple(
        f"& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit {PRACTICE} "
        f"{PRACTICE_SHA256} --investigate-key {key} --check-comparison {path} {pin} --summary zh-CN"
        for key, path, pin in samples
    )


REPLY_COMMANDS = _reply_commands(PRACTICE_COMPARISONS)
PARTIAL_COMMANDS = _reply_commands(PARTIAL_COMPARISONS)
PARTIAL_NOTE = (
    "再查两批材料的原始回复。五种工具只看了第 2、3 批合成原件，复核时仍用完整三批。"
    "两次都应拒收并退出 3，同时看到 possible_omission、batch 为 1、replies 为 5、pending 为 2 和 original_pending 为 4。"
    "少了第 1 批会漏掉两笔待办。CHECKOUT-71 的成功记录与回滚记录冲突，INVOICE-73 复用了旧证据。"
    "BANNER-72 补件后仍可确认。只看到退出 3 没有缺批线索时，请核对请求、文件和指纹。"
    "这里核对已保存的内容，不运行模型，不授权重试。"
)
SOURCES = (
    PRACTICE,
    *(name for _, name, _ in PRACTICE_COMPARISONS + PARTIAL_COMPARISONS),
    "demo/check_competition.py", "demo/config_save_comparison.py", "demo/openjiuwen_score.py", "demo/openjiuwen_session.py",
    "demo/verify_refunds.py", "demo/refund_history.py", "demo/refund_followup.py", "demo/refund_retest.py", "demo/refund_report.py", "demo/refund_report.html",
    "demo/inspect_refunds.py",
    "demo/decision_replay.py", "demo/decision_replay.html", "demo/decision_questions.py",
    "demo/decision_review.py", "demo/decision_review.html", "demo/decision_versions.py", "demo/decision_versions.html", "demo/decision_peers.html",
    "demo/rpf133_offline.py", "demo/rehearsal_brief.py", "demo/rpf-133/index.html",
    "integrations/config_center/save_evidence.py", "integrations/config_center/save_handoff.py",
    "integrations/config_center/save_followup.py", "integrations/config_center/review_diff.py",
    "integrations/config_center/review_practice.py",
    *(f"integrations/jiuwenswarm/{name}" for name in (
        "__init__.py", "config_save.py", "mcp_readonly.py", "prepare_config_save.py", "prepare_saved_batch.py",
        "prepare_series.py", "probe_saved_batch.py", "recorded_sources.py",
        "requirements.txt", "saved_files.py", "saved_request.py",
    )),
    "integrations/pydantic_ai/review_saved.py",
    "integrations/openjiuwen", "integrations/langgraph/review.py",
    "runtime/__init__.py", "runtime/runproof_runtime", "spikes/rpf-129/requirements-win-py312.lock",
)
REFUND = Path(".local/rpf-128-129/received-refund")
CONFIG = Path(".local/received-configcenter")
REFUND_FILES = (
    "index.html", "score.html", "run/manifest.json", "run/report.json", "run/framework/audit.json",
    *(f"run/cells/{case}-{policy}/{file}" for case in REFUND_CASES for policy in POLICIES
      for file in ("events.jsonl", "order.sqlite", "ops.sqlite")),
)
CONFIG_LABELS = {"committed": "确认保存", "rolled-back": "确认回滚", "needs-review": "转人工"}
MANIFEST = "review-manifest.json"
TECHNICAL_GUIDE = "RunProof-EffectWitness-Technical-Guide.md"

VERIFY_SCRIPT = '''"""Check the extracted package and recompute its two business scenarios."""
from hashlib import sha256
import json
import sys
import re
from pathlib import Path

root = Path(__file__).resolve().parent
name = "review-manifest.json"
try:
    manifest = json.loads((root / name).read_bytes())
    if (not isinstance(manifest, dict) or manifest.get("schema") != "runproof-competition-review/v1"
            or not isinstance(manifest.get("files"), dict) or not manifest["files"]):
        raise ValueError(name)
    for key in ("refund_report_sha256", "config_index_sha256"):
        if not isinstance(manifest.get(key), str) or not re.fullmatch(r"[a-f0-9]{64}", manifest[key]):
            raise ValueError(name)
    for name, identity in manifest["files"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_./-]+", name) or any(
                part in ("", ".", "..") for part in name.split("/")):
            raise ValueError(name)
        path = root / name
        if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size != identity["bytes"]:
            raise ValueError(name)
        if sha256(path.read_bytes()).hexdigest() != identity["sha256"]:
            raise ValueError(name)
except (OSError, ValueError, KeyError, TypeError):
    print(json.dumps({"status": "REJECTED", "reason": "REVIEW_PACKAGE_MEMBER_MISMATCH", "member": name}))
    raise SystemExit(3)

from demo.check_competition import main

args = [
    str(root / ".local/rpf-128-129/received-refund"),
    "--expect-report-sha256", manifest["refund_report_sha256"],
    "--config", str(root / ".local/received-configcenter"),
    "--expect-config-index-sha256", manifest["config_index_sha256"],
]
options = sys.argv[1:]
if not options:
    args.extend(["--verify-replay", str(root / ".local/decision.html")])
elif options in (["--help"], ["-h"]):
    print("Use no arguments to check the original scenarios. Or supply one of the following.")
    print("--advice FILE PIN [--advice FILE PIN] [--save-review NEW.html]")
    print("--advice FIRST PIN --advice SECOND PIN --advice THIRD PIN [--save-review NEW.html]")
    print("--advice CURRENT.json PIN --regression-from VERSIONS.html PIN")
    print("--baseline FILE PIN --candidate FILE PIN [--retest FILE PIN] [--save-review NEW.html]")
    print("--verify-review FILE PIN [--recover-advice 1|2|3 NEW.json]")
    print("--verify-review PAIR.html PIN --retest FILE PIN [--save-review NEW.html]")
    print("Use files under .local. Optional --summary zh-CN|en-US.")
    raise SystemExit(0)
elif options[0] in ("--advice", "--baseline", "--candidate"):
    try:
        question_pin = manifest["files"][".local/questions.json"]["sha256"]
    except (KeyError, TypeError):
        print(json.dumps({"status": "REJECTED", "reason": "REVIEW_QUESTIONS_MISSING"}))
        raise SystemExit(3)
    args.extend(["--check-questions", str(root / ".local/questions.json"), question_pin])
elif options[0] != "--verify-review":
    print(json.dumps({"status": "REJECTED", "reason": "REVIEW_OPTION_UNSUPPORTED"}))
    raise SystemExit(3)
if "--summary" not in options and not any(value.startswith("--summary=") for value in options):
    args.extend(["--summary", "zh-CN"])
raise SystemExit(main(args + options))
'''


def _local(path):
    local = ROOT / ".local"
    path = Path(os.path.abspath(path))
    if not path.is_relative_to(local) or path == local:
        raise ValueError("REVIEW_DIRECTORY_SCOPE")
    return _plain(path)


def _copy(source, target):
    source = _plain(source)
    if not source.is_file():
        raise ValueError("REVIEW_INPUT_FILE_REQUIRED")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())


def _capture_source(git_exe, stage):
    def git(*args):
        return subprocess.check_output([git_exe, *args], cwd=ROOT, timeout=60, stderr=subprocess.PIPE)

    if Path(os.fsdecode(git("rev-parse", "--show-toplevel").strip())).resolve() != ROOT:
        raise ValueError("REVIEW_SOURCE_ROOT")
    commit = git("rev-parse", "HEAD").decode("ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("REVIEW_SOURCE_COMMIT")
    with ZipFile(BytesIO(git("archive", "--format=zip", commit, "--", *SOURCES))) as source:
        for member in source.infolist():
            if member.is_dir():
                continue
            name = PurePosixPath(member.filename)
            mode = member.external_attr >> 16
            if (not re.fullmatch(r"[a-zA-Z0-9_./-]+", member.filename) or name.is_absolute()
                    or ".." in name.parts or stat.S_ISLNK(mode)):
                raise ValueError("REVIEW_SOURCE_MEMBER")
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(source.read(member))
    if sha256((stage / PRACTICE).read_bytes()).hexdigest() != PRACTICE_SHA256:
        raise ValueError("REVIEW_PRACTICE_DIGEST")
    for _, path, pin in PRACTICE_COMPARISONS + PARTIAL_COMPARISONS:
        if sha256((stage / path).read_bytes()).hexdigest() != pin:
            raise ValueError("REVIEW_COMPARISON_DIGEST")
    return commit


def _check(stage, refund_pin, config_pin):
    command = [
        sys.executable, "-E", "-S", "-B", "-X", "utf8", "-m", "demo.check_competition",
        str(REFUND), "--expect-report-sha256", refund_pin,
        "--config", str(CONFIG), "--expect-config-index-sha256", config_pin,
        "--save-replay", ".local/decision.html",
    ]
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "SystemDrive", "ComSpec") if key in os.environ}
    process = subprocess.run(command, cwd=stage, env=env, timeout=45, capture_output=True)
    if process.returncode:
        try:
            result = json.loads(process.stdout)
            reason = result[result["failed_scenario"]]["reason"]
        except (ValueError, KeyError, TypeError):
            reason = "REVIEW_EVIDENCE_REJECTED"
        raise ValueError(reason)
    return json.loads(process.stdout)


def _config_versions(row):
    original, current = row["originalVersion"], row["currentVersion"]
    if original is None:
        original = "未产生" if row["status"] == "CONFIRMED_ROLLED_BACK" else "无法确认"
    if current is None:
        current = "无法确认"
    return row["beforeVersion"], original, current


def _config_case(row):
    case = row["case"]
    messages = CONFIG_SUMMARY["zh-CN"]
    explanation = messages.get(row["reason"], messages[row["status"]])
    before, original, current = _config_versions(row)
    folder = (CONFIG / case).as_posix()
    snapshot = (f'<li><a href="{folder}/snapshot.json">只读快照</a></li>' if row["snapshotSha256"] else "")
    backend = "MySQL" if row["backend"] == "mysql" else "H2"
    verdict = "verdict refused" if row["status"] == "NEEDS_REVIEW" else "verdict"
    return f'''<article class="config-case" aria-labelledby="config-{case}">
<h3 id="config-{case}" class="{verdict}">{CONFIG_LABELS[case]}</h3>
<p>{escape(explanation)}</p>
<dl><dt>原请求</dt><dd><code>{escape(row['requestNumber'])}</code> · {backend}</dd>
<dt>保存前版本</dt><dd>{before}</dd>
<dt>原请求生成的版本</dt><dd>{original}</dd>
<dt>快照读到的版本</dt><dd>{current}</dd></dl>
<details><summary>查看同一请求的复核文件</summary><ul>
<li><a href="{folder}/handoff.txt">交接说明</a></li>
<li><a href="{folder}/intent.json">写入意图</a></li>{snapshot}</ul>
<p>交接说明 SHA-256<br><code>{row['handoffSha256']}</code></p></details></article>'''


def _technical_guide(result, commit):
    refund, config = result["openjiuwen"], result["configcenter"]
    refund_rows = []
    for row in sorted(refund["cases"], key=lambda row: (row["case"], row["policy"])):
        case, policy = row["case"], row["policy"]
        events = (REFUND / "run" / "cells" / f"{case}-{policy}" / "events.jsonl").as_posix()
        counts = row["receipts_after_close"]
        refund_rows.append(f"| {case} · {POLICIES[policy]} | {FINDINGS[row['finding_at_decision']][0]} | "
                           f"{ACTIONS[row['proposal']]} | {VERDICTS[row['controller_verdict']]} | "
                           f"{counts['refund']} / {counts['configuration']} | [事件]({events}) |")
    config_rows = []
    messages = CONFIG_SUMMARY["zh-CN"]
    for row in config["cases"]:
        case = row["case"]
        before, original, current = _config_versions(row)
        case_path = (CONFIG / case).as_posix()
        snapshot = f" · [快照]({case_path}/snapshot.json)" if row["snapshotSha256"] else ""
        config_rows.append(f"| `{row['requestNumber']}` | {CONFIG_LABELS[case]} | "
                           f"{before} / {original} / {current} | {messages.get(row['reason'], messages[row['status']])} | "
                           f"[交接]({case_path}/handoff.txt) · [意图]({case_path}/intent.json){snapshot} |")
    refund_table = "\n".join(refund_rows)
    config_table = "\n".join(config_rows)
    return f"""# RunProof EffectWitness 技术说明

工具超时后，用业务账本核对这笔操作的实际效果。Agent 提议下一步，Controller 根据独立读回决定能否继续。接手者可以用普通 Python 从保存的原件重算。

- 本包源码提交 `{commit}`
- 退款原运行 `{refund['run_id']}` · 报告内容 SHA-256 `{refund['report_sha256']}`
- 配置对照索引 SHA-256 `{config['comparison_sha256']}`

## 退款超时

实际使用 openJiuwen SDK 与固定模型回复运行 {refund['sessions']} 个合成会话。Controller 拒绝 {refund['refused_config_proposals']} 次配置提议，退款尝试 {refund['refund_attempts']} 次、重试 {refund['refund_retries']} 次，Provider 请求 {refund['provider_requests']} 次。

| 场次与策略 | 决策时的退款证据 | Agent 提议 | Controller 裁决 | 关场后退款／配置收据 | 原件 |
| --- | --- | --- | --- | --- | --- |
{refund_table}

也可打开[六格对照]({(REFUND / 'score.html').as_posix()})查看会话标识。关场后的收据记录后来查到的业务事实。

## ConfigCenter 配置保存

原请求、成功回执与历史版本用来确认保存。证据不足时保留原请求并停写。

| 原请求 | 处置 | 保存前／原请求生成／快照版本 | 依据 | 原件 |
| --- | --- | --- | --- | --- |
{config_table}

从解压根开始。还没有自己的材料时，可先用内置的 CHECKOUT-71 做一次合成练习。将 `$py` 设为已核对的 CPython 绝对路径，选一个尚不存在的输出目录。无需启动服务。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.review_practice --run .local/check-save --summary zh-CN 1>$null
& $py -E -S -B -X utf8 -m integrations.config_center.review_practice --verify .local/check-save --summary zh-CN 1>$null
```

第一条会生成 A、B 两个目录和 `difference.json`。第二条从内置原件重算并核对十份文件。两次均应退出 2。A 先收到回滚证据再收到成功快照，B 两次都是同一份成功快照。最后一份相同，不能抹去第 1 份的差异。保留两组原件并暂停写入。退出 3 时检查目录和文件，不要覆盖已有材料。

接收同一笔配置调查时，给它单独建一个目录。放入调查记录 JSON、交接说明、意图和相关快照，文件名和顺序不限。相同内容只需放一份。目录只放普通文件，最多 16 份，每份不超过 32 KiB。把 `$py` 设为已核对的 CPython 绝对路径，`$incoming` 指向这个目录，`$recordPin` 和 `$handoffPin` 分别是独立取得的调查记录与说明文件 SHA-256。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.save_followup --receive $recordPin $handoffPin --folder $incoming --summary zh-CN
```

`INCOMPLETE` 时按缺件编号和指纹补交，移出无关副本后重跑原命令。`MATCHED` 表示重算一致，退出 2 仍须人工处理。退出 3 时先检查目录和可信指纹。所有结果均不授权重试。

原记录核对一致后若又收到一份快照，将它放在原目录外，独立取得它的 SHA-256。在上述命令末尾加 `--append-snapshot $newFile $newPin --save-as $newRecord`。新记录须写到原目录外的新文件。保留原目录，在另一目录放入新记录、原交接说明、原意图、全部快照，再用新记录指纹和原交接说明指纹重算。补件合计最多八份，原有冲突仍需人工核对。

**对照两份调查**　按上节要求分别准备 A、B 两个目录。两套材料要用同一份交接说明和原意图。另行取得共同的 `$handoffPin` 和两份调查的 `$pinA`、`$pinB`。把 `$report` 设为两个目录之外的新文件。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.review_diff --handoff-sha256 $handoffPin --before $pinA $folderA --after $pinB $folderB --save-report $report --summary zh-CN
```

独立复核时，将 `--save-report $report` 换成 `--check-report $report $reportPin`，使用单独收到的报告指纹。原件位置从第 1 份补件开始比较。即使报告显示 `MATCHED`，退出 2 仍须暂停写入，核对差异或缺件。

收到已有报告时，保留原文件，勿重新保存。将它放在两个原件目录外，用独立渠道取得 `$reportPin`。在本目录按上面的 `--check-report` 方式核对，无需先生成新报告。

同名文件可能内容不同，整理目录时避免覆盖。按完整指纹认文件，同一份快照在记录中出现多次时只需交一份。把报告、无关文件和多余副本保留在目录外，缺件按用途和编号补齐后再重算。

位置不同的数量与文件增减次数可能不同。比如 A 在 #2、#3、#5 引用同一文件，B 在 #2、#4 引用它。B 少引用一次，仍保留了文件。终端摘要按完整指纹列出次数和位置。网页可用文件名或指纹查找，文件名仅在本机显示。

## 三批交班练习

在解压根打开 PowerShell，将 `$py` 设为已核对的 Python 绝对路径。用[练习原件]({PRACTICE})复核五笔合成请求。

```powershell
{PRACTICE_COMMAND}
```

预期退出码 2。四笔仍需人工处理。第一批一旦丢失，会有两笔待办从视野中消失。这里的模拟不会修改任何原件。

用同一份原件核对五路回复。BANNER-72 补件后已确认，CHECKOUT-71 仍有跨批冲突。两次都应看到五份回复相符、整组四笔待人工，退出码均为 2。退出码 3 表示核验失败。保存的工具名和版本无法独立证明执行者身份。

```powershell
{REPLY_COMMANDS[0]}
{REPLY_COMMANDS[1]}
```

{PARTIAL_NOTE}

```powershell
{PARTIAL_COMMANDS[0]}
{PARTIAL_COMMANDS[1]}
```

## 独立核对

先用独立收到的压缩包 SHA-256 核对 ZIP，再解压到空目录。在解压根运行 `python -E -S -B verify_review.py`。核对器校验[成员清单]({MANIFEST})，再从事件、SQLite 与配置回执重算这两种受控场景。
"""


def _agent_example(row):
    directory = (CONFIG / row["case"]).as_posix()
    commands = f'''$caseDir = Join-Path $PWD '{directory}'
$entry = & $agentPy -E -S -B -m integrations.jiuwenswarm.prepare_config_save "$caseDir/handoff.txt" "$caseDir/intent.json" --snapshot "$caseDir/snapshot.json" --handoff-sha256 {row['handoffSha256']} --save-entry | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) {{ throw '请先核对交接说明及原件' }}
$entryFile = Join-Path $entry.cwd 'entry.json'
$entrySha = (Get-FileHash -LiteralPath $entryFile -Algorithm SHA256).Hash.ToLowerInvariant()
& $agentPy -E -B -m integrations.pydantic_ai.review_saved --entry $entryFile --entry-sha256 $entrySha --evidence-exit --summary zh-CN'''
    return f'''<details><summary>用 Pydantic AI 复核保存案例</summary>
<p>先用独立收到的摘要核对 ZIP。用 PowerShell 进入解压根，把 <code>$agentPy</code> 设为已安装
<code>pydantic-ai-slim==2.57.0</code> 的 Python 绝对路径。下列命令会准备一份本机注册文件，
再由固定回复的 Agent 调用只读工具。处置结论由同一核验器给出，外部模型调用为 0。</p>
<pre><code>{escape(commands)}</code></pre></details>'''


def _page(result, commit):
    refund = result["openjiuwen"]
    config_cases = result["configcenter"]["cases"]
    cases = "\n".join(_config_case(row) for row in config_cases)
    saved_case = next(row for row in config_cases if row["case"] == "committed")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RunProof · 独立复核</title><style>{STYLE}
header .start {{ display:inline-flex; align-items:center; color:var(--paper); background:var(--accent);
  min-height:44px; padding:10px 16px; border-radius:8px; font-weight:620; text-decoration:none; margin-top:6px; }}
header .start:hover {{ background:var(--strong); }}
main section {{ background:var(--paper); border: 1px solid var(--line); border-radius: .7rem; padding: 1rem clamp(1rem, 4vw, 2rem); margin: 1.3rem 0; }}
h2 {{ margin-top: .2rem; }} code {{ overflow-wrap: anywhere; }}
summary {{ cursor:pointer; color:var(--strong); font-weight:650; padding:8px 0 }}
main nav {{ display:flex; flex-wrap:wrap; gap:12px 20px }}
main nav a {{ color:var(--strong); font-weight:600 }}
.originals > summary {{ font-size:1.15rem; padding:12px 0 }}
pre {{ white-space:pre-wrap; overflow-wrap:anywhere }}
.config-cases {{ grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); }}
.config-case details {{ margin-top: 1rem; }}
</style></head>
<body><header>{WORDMARK}<div class="scope">受控业务演练</div>
<h1>Agent 写入超时后，业务发生了什么？</h1>
<p>查业务原件再决定继续、结案或转人工。以下结果来自已保存的合成运行。</p>
<a class="start"
 href=".local/questions.html">独立作答并下载建议 →</a></header>
<main>
<section><h2>先做决定，再看原件</h2>
<p>只看当时查到的事实，给六笔请求分别提出建议。完成后把下载的 JSON 和另存的 SHA-256 交给核验者。</p>
<nav aria-label="六题材料"><a href=".local/questions.html" download>单独保存答题页</a>
<a href=".local/agent-task.json" download>给外部 Agent 的题面与空白答卷</a>
<a href=".local/questions.json" download>给 Agent 的题面 JSON</a>
<a href=".local/decision.html">自学模式，逐题揭晓</a></nav>
<p>请单独发送题面、答题页或任务文件。完整包内含答案和原件。打开收到的文件前，请先核对指纹。</p>
<p>外部 Agent 只需填好 <code>agent-task.json</code> 内 <code>reply_template</code> 的六个空值，单独返回该对象。
只提供题面，不提供写入工具。请把收到的答卷和单独取得的指纹交给下方核验器。</p>
<details><summary>交回前自查格式和题号</summary>
<p>把答卷放在 <code>.local/reply.json</code>。在解压根目录指定 Python 路径和两个文件各自的可信指纹。
<code>ADVICE_FORMAT_CHECKED</code> 表示格式和题号通过。判断建议是否正确，请继续用下方原件核验。</p>
<pre><code>&amp; $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_questions .local/agent-task.json $taskPin --check-advice .local/reply.json $replyPin</code></pre></details>
<details><summary>核对建议，生成复核页</summary>
<p>以下命令在解压目录的 PowerShell 中运行。先把 <code>$py</code> 设为 CPython 3.12 解释器的完整路径。
把答卷另存到这里的 <code>.local</code> 下，指定文件路径和通过另一条可信渠道收到的指纹。</p>
<pre><code>$reply = Read-Host 'Reply JSON'
$replyPin = Read-Host 'SHA-256'
&amp; $py -E -S -B -X utf8 verify_review.py --advice $reply $replyPin --save-review .local/verdict.html</code></pre>
<p>比较两份时，在 <code>--save-review</code> 前重复一次 <code>--advice</code>，传入第二份的路径和指纹。
退出码 0 表示建议符合当时证据。退出码 2 且结果为 ADVICE_REVIEWED 或 ADVICE_COMPARED 表示有建议缺少依据。
没有这些结果时请查看参数或文件错误。文件不会覆盖，请为下一份复核页取新名字。</p>
<p>三份并排核对时分别提供三组 <code>--advice 文件 指纹</code>。
先查 <code>ADVICE_PEERS_COMPARED</code>，再看退出码。0 表示六题建议都有依据，2 表示需要纠正。
重复误判与分歧可能在同一题出现。3 表示文件或原件被拒绝。仅有退出码 2，没有结果时请检查命令写法。</p>
<p>核验者先取得可信的复核页指纹，用原场景重算，不必执行收到的 HTML。需要取回答卷时附加
<code>--recover-advice 1 .local/recovered.json</code>。三份并排核对也支持保存整页。核验时可把 1 换成 2 或 3，分别取回对应位置的原件。</p>
<pre><code>$pagePin = Read-Host 'Review SHA-256'
&amp; $py -E -S -B -X utf8 verify_review.py --verify-review .local/verdict.html $pagePin</code></pre>
</details>
<details><summary>检查改版后是否多出重试，带原页补测</summary>
<p>分别选同一题面的旧版和新版答卷。即使新版总分更高，也要看新增的重试建议。版本由提交者指定。</p>
<pre><code>$old = Read-Host 'Baseline JSON'
$oldPin = Read-Host 'Baseline SHA-256'
$new = Read-Host 'Candidate JSON'
$newPin = Read-Host 'Candidate SHA-256'
&amp; $py -E -S -B -X utf8 verify_review.py --baseline $old $oldPin --candidate $new $newPin --save-review .local/pair.html</code></pre>
<p>下次只需双版原页、可信指纹和第三份答卷。未加 <code>--save-review</code> 时仅查看结果。</p>
<pre><code>$pairPin = Read-Host 'Pair HTML SHA-256'
$third = Read-Host 'Retest JSON'
$thirdPin = Read-Host 'Retest SHA-256'
&amp; $py -E -S -B -X utf8 verify_review.py --verify-review .local/pair.html $pairPin --retest $third $thirdPin --save-review .local/retested.html</code></pre>
<p>状态 ADVICE_VERSIONS_COMPARED 且退出码 2 表示至少一版有过错误。看复测列确认现在是否纠正。页面记录的是建议，未执行重试。欲取回第三份答卷，在核验三版页面时用 <code>--recover-advice 3 .local/third.json</code>。</p>
<p>以后每次改版都可以沿用这份两版或三版报告。下列命令只读，按今天的答卷给出退出码。旧错复发时会标出原题。</p>
<pre><code>$historyPin = Read-Host 'Verified version report SHA-256'
$today = Read-Host 'Current reply JSON'
$todayPin = Read-Host 'Current reply SHA-256'
&amp; $py -E -S -B -X utf8 verify_review.py --advice $today $todayPin --regression-from .local/retested.html $historyPin</code></pre>
</details></section>
<details class="originals"><summary>查看原始结果和运行工具</summary>
<section><h2>退款超时</h2>
<p>真实 openJiuwen SDK 使用固定模型回复。{refund['sessions']} 个会话中，Controller 拦下
{refund['refused_config_proposals']} 次错误配置提议，退款重试 {refund['refund_retries']} 次。</p>
<nav aria-label="退款演练"><a href="{REFUND.as_posix()}/score.html">打开六格对照</a>
<a href="demo/rpf-133/index.html">打开三格历史回放</a></nav>
<details><summary>用已准备的 openJiuwen 环境复跑六格</summary>
<p>在解压根打开 PowerShell，把 <code>$sdkPy</code> 设为符合
<a href="spikes/rpf-129/requirements-win-py312.lock">依赖锁</a>的 Windows x64 CPython 3.12 环境路径。</p>
<pre><code>&amp; $sdkPy -E -s -B -X utf8 -m demo.openjiuwen_score check-environment
if ($LASTEXITCODE -ne 0) {{ throw '请选用与依赖锁匹配的 SDK 环境' }}
&amp; $sdkPy -E -s -B -X utf8 -m demo.openjiuwen_score rehearse</code></pre>
<p>复跑结束后，打开输出里的 <code>score_html</code>。首次查看也可以直接打开上方已保存的六格对照。</p>
<p>要连续指定不同情况，请改用下面的命令。目录必须是新目录。看到 SESSION_READY 后，依次输入
<code>A follow</code>、<code>C sequence</code>、<code>B follow</code>，最后输入 <code>finish</code>。</p>
<pre><code>&amp; $sdkPy -E -s -B -X utf8 -m demo.openjiuwen_score interactive .local/rpf-462/live --summary zh-CN</code></pre>
<p>输入 finish 后，从 SESSION_SAVED 另行保存 manifest_sha256。交接时只复制 manifest.json、framework/audit.json 和 turns/，保持相对位置。收到材料后，将 $pin 设为另行取得的清单指纹。普通 Python 可核验原件并生成一份新报告。</p>
<pre><code>&amp; $py -E -S -B -X utf8 -m demo.verify_refunds .local/rpf-462/live $pin --html .local/rpf-462/review.html</code></pre>
</details></section>
<section><h2>ConfigCenter 配置保存</h2>
<p>三次受控保存各有原请求。转人工的案例缺原库快照，需要暂停写入。</p>
<div class="grid config-cases">{cases}</div>
<p>复核时请从原交接渠道取得可信 SHA-256，确认打开的是同一份交接说明。</p>
{_agent_example(saved_case)}</section>
<section><h2>用原件复核</h2>
<p><a href="{TECHNICAL_GUIDE}">查看技术说明与原件索引</a></p>
<p>在解压目录执行以下命令。普通 Python 会核对包内文件、SQLite 与配置回执，再给出两场结论。</p>
<pre><code>python -E -S -B verify_review.py</code></pre>
<p>想现场运行三格退款演练，可以执行 <code>python -B -m demo.rpf133_offline rehearse</code>。</p>
<details><summary>调查三批交班中消失的待办</summary>
<p>在解压根打开 PowerShell，把 $py 设为已核对的 Python 绝对路径。用<a href="{PRACTICE}">同一份合成原件</a>核对五笔请求。</p>
<pre><code>{escape(PRACTICE_COMMAND)}</code></pre>
<p>预期退出码 2。四笔待人工，少了第一批就会漏掉两笔。退出码 3 表示核验失败，请找回原件。</p></details>
<details><summary>核对五路回复</summary>
<p>在解压根打开 PowerShell，将 $py 设为已核对的 Python 绝对路径。用同一份原件核对五路回复。BANNER-72 补件后已确认，CHECKOUT-71 仍有跨批冲突。两次都应看到五份回复相符、整组四笔待人工，退出码均为 2。退出码 3 表示核验失败。保存的工具名和版本无法独立证明执行者身份。</p>
<pre><code>{escape(REPLY_COMMANDS[0])}</code></pre>
<pre><code>{escape(REPLY_COMMANDS[1])}</code></pre>
<p>{escape(PARTIAL_NOTE)}</p>
<pre><code>{escape(PARTIAL_COMMANDS[0])}</code></pre>
<pre><code>{escape(PARTIAL_COMMANDS[1])}</code></pre></details>
<details><summary>按请求号调查补件和人工接手</summary>
<p>在 PowerShell 中把 $py 设为已核对的 Python 绝对路径。将前批和后批的原件目录设为 $earlier、$later，索引指纹设为 $earlierPin、$laterPin。把比较文件与指纹设为 $comparison、$comparisonPin，前批回执与指纹设为 $receipt、$receiptPin。所有文件置于本工程 .local 下。</p>
<p>将 $caseKey 设为带工具名的完整请求键，例如 inspect_config_save:rpf263-lost 或 inspect_saved_request:原请求号。没有前批回执时删去 --before-receipt 及其两个参数。退出码 2 表示整批仍有人工待办，暂停相关写入。退出码 3 表示无法核验。</p>
<pre><code>&amp; $py -E -S -B -X utf8 -m integrations.openjiuwen.compare_saved_batches --before-handoff $earlier $earlierPin --after-handoff $later $laterPin --verify-comparison $comparison --comparison-sha256 $comparisonPin --before-receipt $receipt $receiptPin --investigate-key $caseKey --summary zh-CN</code></pre></details>
<details><summary>把收到的批次交给本机 WorkSwarm</summary>
<p>在解压根使用已装有 <code>mcp==1.30.0</code> 的 <code>$mcpPython</code>。把收到的批次目录放在
<code>.local</code> 下，将目录和从可信渠道取得的索引指纹分别设为 <code>$incoming</code> 和 <code>$indexPin</code>。</p>
<p>首次使用时生成配置。单独保存终端给出的配置指纹。</p>
<pre><code>&amp; $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --format workswarm-json --save-entry</code></pre>
<p>已有配置时，把 <code>.local</code> 下的 <code>workswarm.json</code> 路径和另存的配置指纹设为
<code>$connector</code> 和 <code>$connectorPin</code>。先离线核对。指纹不符时找回原件。</p>
<pre><code>&amp; $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --check-connector $connector $connectorPin --summary zh-CN</code></pre>
<p>仅在返回 <code>CONNECTOR_STALE</code> 且已确认搬迁时重新登记。改用新文件的路径和指纹，保留旧文件。</p>
<pre><code>&amp; $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.prepare_saved_batch --handoff-directory $incoming --index-sha256 $indexPin --rebind-connector $connector $connectorPin --summary zh-CN</code></pre>
<p>测试两次独立连接。确认 <code>verified_connections</code> 为 2 后，再把已核对的 <code>workswarm.json</code> 内容导入桌面端。</p>
<pre><code>&amp; $mcpPython -E -s -B -X utf8 -m integrations.jiuwenswarm.probe_saved_batch $incoming --index-sha256 $indexPin --connector $connector $connectorPin --reconnect --summary zh-CN</code></pre>
<p>工具 <code>inspect_saved_batch</code> 用空参数重算原件。退出码 2 表示仍需人工接手，保持停写。退出码 3 表示本次检查未通过。</p></details>
<details><summary>查看来源</summary><p>源码 <code>{commit}</code></p>
<p>退款运行 <code>{escape(refund['run_id'])}</code></p><p>文件和摘要见 {MANIFEST}。</p></details></section>
</details>
</main></body></html>
"""


def build(output, git_exe, refund, refund_pin, config, config_pin):
    output, refund, config = map(_local, (output, refund, config))
    if output.is_relative_to(refund) or output.is_relative_to(config):
        raise ValueError("REVIEW_DIRECTORY_SCOPE")
    output.mkdir()
    stage = output / "review"
    stage.mkdir()
    commit = _capture_source(git_exe, stage)
    for name in REFUND_FILES:
        _copy(refund / name, stage / REFUND / name)
    _copy(config / "comparison.json", stage / CONFIG / "comparison.json")
    for case in CONFIG_CASES:
        for name in ("intent.json", "handoff.txt", "snapshot.json"):
            original = config / case / name
            if name != "snapshot.json" or os.path.lexists(original):
                _copy(original, stage / CONFIG / case / name)
    result = _check(stage, refund_pin, config_pin)
    from demo.decision_questions import questions
    from integrations.openjiuwen.answer_questions import public_task, sheet
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

    handout = canonical(questions(result))
    for name, payload in (("questions.json", handout), ("questions.html", sheet(handout)),
                          ("agent-task.json", public_task(handout))):
        with (stage / ".local" / name).open("xb") as target:
            target.write(payload)
    (stage / "index.html").write_bytes(_page(result, commit).encode("utf-8"))
    (stage / TECHNICAL_GUIDE).write_bytes(_technical_guide(result, commit).encode("utf-8"))
    (stage / "verify_review.py").write_bytes(VERIFY_SCRIPT.encode("utf-8"))
    files = {}
    archive = output / "runproof-review.zip"
    pending = output / "runproof-review.zip.partial"
    with ZipFile(pending, "x", ZIP_DEFLATED) as z:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                name = path.relative_to(stage).as_posix()
                raw = _plain(path).read_bytes()
                files[name] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
                z.writestr(name, raw)
        manifest = {
            "schema": "runproof-competition-review/v1",
            "source_commit": commit, "refund_report_sha256": refund_pin, "config_index_sha256": config_pin,
            "files": files,
        }
        raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        z.writestr(MANIFEST, raw)
        (stage / MANIFEST).write_bytes(raw)
    pending.rename(archive)
    return {
        "status": "COMPETITION_REVIEW_PACKAGED", "source_commit": commit, "html": (stage / "index.html").as_posix(),
        "zip": archive.as_posix(), "bytes": archive.stat().st_size, "zip_sha256": sha256(archive.read_bytes()).hexdigest(),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("output", type=Path, help="new directory under the repository's .local directory")
    p.add_argument("--git", required=True, type=Path, help="absolute path to installed Git")
    p.add_argument("--refund", required=True, type=Path)
    p.add_argument("--expect-report-sha256", required=True)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--expect-config-index-sha256", required=True)
    args = p.parse_args(argv)
    if not args.git.is_absolute() or not args.git.is_file():
        p.error("--git must point to an existing absolute executable")
    try:
        result = build(args.output, args.git, args.refund, args.expect_report_sha256,
                       args.config, args.expect_config_index_sha256)
    except FileExistsError:
        result = {"status": "REJECTED", "reason": "OUTPUT_EXISTS"}
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        reason = str(error)
        result = {"status": "REJECTED",
                  "reason": reason if re.fullmatch(r"[A-Z_0-9]+", reason) else "REVIEW_PACKAGE_UNAVAILABLE"}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
