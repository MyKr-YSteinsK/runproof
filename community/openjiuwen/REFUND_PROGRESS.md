# 补齐原件后还要查什么？

上一班查两笔各 25 元的退款，手上只有登记表。向导出方要了两张表，也向财务方要了审批流水。两张表先到，合计 50 元，符合登记上限。**财务方还没交件，调查仍需继续。** 最后收到的审批只允许 49.99 元。三份材料齐了，还得找财务方核对这 1 分。

**English quick start.** From a trusted checkout with PowerShell and CPython 3.11 or 3.12, run the first three blocks in order. Open the verified page and select **English**. Both exports match. An independent approval is one cent below the journal total. Exit 2 means review is required. Keep the initial and latest hashes separately. Receipt of all files cannot establish customer settlement.

另一人已经从同一调查收过一批原件时，可[直接核对两份进度](REFUND_COMBINED.md#从两份现有进度接手)。双方的原记录会分别保留，不需要拆包找文件。

## 从三份缺件开始

以下是合成原件，保管方和接收方在同一台机器上练习。每轮用新目录。普通 Python 无需安装其他模块。在可信源码根目录打开 PowerShell。

```powershell
$tool = 'community/openjiuwen/review_cutoff.py'
$work = Join-Path '.local' ('receive-' + [guid]::NewGuid().ToString('N'))
$cap = 4999
$first = python -I -S -B -X utf8 $tool practice --approved-minor $cap --out "$work/start" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or -not $first.remaining.journal) { throw '检查缺件清单' }
$anchor = @('--expect-start-sha256', $first.start_sha256)
$files = $first.originals
$first.remaining
```

`start/audit/` 是接手时的调查，`start/originals/` 里的三件材料模拟分别送达。实际交班先[验明原调查和独立来源](REFUND_CUTOFF.md#交给另一人复算)，把核验过的 `audit_sha256` 单独保存为起点。流水指纹应来自财务方。不能拿新到的文件给自己设定预期。

## 先交两张表

```powershell
$pair = python -I -S -B -X utf8 $tool resume --folder $first.folder @anchor --original "$files/previous.json" --original "$files/current.json" --out "$work/tables" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $pair.remaining.journal -ne $first.journal_sha256) { throw '检查流水要求' }
$last = @('--expect-progress-sha256', $pair.progress_sha256)
$pair | Select-Object html, filled, remaining, issues
```

这时 `issues` 为空。打开 `$pair.html`，仍能看到要向谁索取流水、原来要求的指纹，以及第 1 次补件查了哪些工具。把 `progress_sha256` 和起点单独保管，下一班需要两者。

## 再交审批流水

```powershell
$expected = if ($cap -eq 5000) { 0 } else { 2 }
$final = python -I -S -B -X utf8 $tool resume --folder $pair.folder @anchor @last --original "$files/journal.json" --out "$work/finance" | ConvertFrom-Json
if ($LASTEXITCODE -ne $expected) { throw '检查流水核对结果' }
$latest = @('--expect-progress-sha256', $final.progress_sha256)
$seen = python -I -S -B -X utf8 $tool verify-progress --folder $final.folder @anchor @latest | ConvertFrom-Json
if ($LASTEXITCODE -ne $expected -or $seen.audit_sha256 -ne $final.audit_sha256) { throw '检查交接历史' }
$seen | Select-Object html, status, issues, over_cap, last_checks
```

打开 `$seen.html`，点“打开最新调查和原行”。流水中 R1 通知了两次，金额只记一次。R1、R2 各计 25 元。从“最初交班”逐次看旧结论。付款是否到账、能否再操作仍要另行确认。

只把第一步的 `$cap` 改为 `5000`，从头再跑一轮。最后两次命令应退出 **0**，`over_cap` 为空。若把新流水误交给原来 4999 分的调查，应拒收。

## 换人复核

从可信来源取得[核对财务流水的十个文件](REFUND_CUTOFF.md#交给另一人复算)，再取同一版本的 [refund_progress.py](refund_progress.py) 和 [refund_progress_view.py](refund_progress_view.py)，共十二个。保持 `packages/` 层级。整份 `progress/` 和工具分开放。在工具目录运行。

```powershell
$folder = Read-Host '收到的 progress 目录'
$start = (Read-Host '另存的首次调查 SHA-256').Trim()
$head = (Read-Host '另存的最新进度 SHA-256').Trim()
python -I -S -B -X utf8 review_cutoff.py verify-progress --folder $folder --expect-start-sha256 $start --expect-progress-sha256 $head
```

每次核验从 `step-00` 起复算原件、两版调查、流水比对、补件顺序、结论和页面。退出 **0** 表示在所交范围内未见差异，**2** 表示仍有缺件或疑点，**3** 表示输入或运行无效。先核验，再开页面。`run.json` 是发件人当次的运行记录，另存于交件目录外，不能代替独立保存的指纹。

| 遇到什么 | 怎么处理 |
| --- | --- |
| 还在等原件 | 看 `remaining`。`previous` 与 `current` 找两次导出的保管人，`journal` 找财务方。传入 1 至 3 个 `--original`，顺序与文件名不限，按原始字节核对。 |
| `UNREQUESTED_ORIGINAL` 或 `UNREADABLE_ORIGINAL` | `input_number` 从 1 开始，按命令顺序指出哪一份不符或不可读。检查账期、版本和传输时的换行变化。整批重新核对，不会先接收其中几件。 |
| `REPEATED_ORIGINAL`、`ALREADY_RECEIVED` | 同次交了两遍或前面已收过。移除多交的那份。若已齐件，按 `issues` 查账。 |
| `WRONG_AUDIT`、`WRONG_PROGRESS`、`PROGRESS_PIN_REQUIRED` | 确认起点和最后一次交接。不能用旧进度指纹继续较新的目录。只有一份旧目录及配套旧指纹时，离线工具无法知道还有更新。 |
| 缺少中间记录，或原件、工具结果、结论、页面复算不一致 | 保留来件，向保管人索取完整未改动的目录。回到最后可信的交接点，不要直接改记录。 |

沿用[账期、审批和流水约定](REFUND_CUTOFF.md)。每份原件不超过 256 KiB，每张表最多 16 行。按同一批次、同一套登记和审批核对。无法证明签发人身份、来源完整性或不存在平行交接。`last_checks` 是本次新增的逻辑检查，普通 Python 会另外重算旧证据。

[用 openJiuwen 接续](../../docs/项目源文件/RUNBOOK.md#从缺件调查继续) · [实测与限制](../../docs/project/STAGE_CLOSEOUT.md#原件收齐后还差一分) · [自动回归](../../ci/test_refund_progress.py)
