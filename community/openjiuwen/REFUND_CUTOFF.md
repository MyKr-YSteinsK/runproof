# 上次没这笔，通知晚到还是导出漏行？

两次财务导出都在手。上次只有 25 元的 R1，本期多了 25 元的 R2。两份表能证明内容变了。要知道上次该不该有 R2，还得知道财务系统**生成上次导出时已经记录到哪一条**。

**English quick start.** Run the two commands below from a trusted checkout with CPython 3.11 or 3.12. Both return 2 because the original review remains open. Open each `audit/index.html` and select **English**. Both have the same original report. With a cutoff at 1, R2 was first recorded later. At 2, the earlier export omitted an existing record. This checks supplied evidence only. It cannot establish settlement or authorize a retry.

拿到缺件的 `audit/` 时，从[上次调查接着收件](REFUND_PROGRESS.md)。沿用已经核验的原始要求，无需重填审批指纹。

## 只改截止位置

在可信源码根目录运行。下文的 `python` 指普通 CPython 3.11 或 3.12。只需要标准库和仓库里的两个插件包。每次指定新目录。

```sh
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py example --through 1 --approved-minor 5000 --out .local/recorded-later
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py example --through 2 --approved-minor 5000 --out .local/export-omission
```

打开各自的 `audit/index.html`。两个 `report_sha256` 应完全相同。流水按收到通知的顺序记录 R1、R2、R1。第 1 和第 3 条内容相同，金额只计一次。上次导出只有 R1，本期的第 1、2 行都是 R1，第 3 行是 R2。

| 改动 | 从哪一行看出 | 接下来查什么 |
| --- | --- | --- |
| `--through 1` | R2 在流水第 2 条才出现。上次没有 R2 符合当时记录。 | 原调查报告仍记录本期新增第 3 行。先核实财务流水的来源与覆盖范围。 |
| `--through 2` | 上次截止到第 2 条。流水中有 R2，表中没有。 | 找导出方核对筛选条件和原始记录。 |
| 在第一条命令里把 `5000` 改成 `4999`，使用新目录 | 登记上限 50 元，审批 APP7 记载 49.99 元。按两张不同回执合计，超过 1 分。 | 凭审批编号核对生效范围，不能用操作员填的上限替代。 |

退出码 **0** 表示所交范围内未见差异，**2** 表示已完成调查，仍有待核对项，**3** 表示输入或核验无效。前两次练习都返回 2。原来要求复核的事项不会因得到解释而自动取消。`findings.previous` 和 `findings.current` 分别列出两版需要解释的行。`journal_totals` 按财务审批计算。

## 接收财务方单独保存的流水

已有 [两版导出的调查](REFUND_REVIEW.md)时，用 `check`。下面从头跑一次独立程序交件。需要 PowerShell、Node.js 22 或 24 和普通 Python。示例目录均应尚不存在。

```powershell
$review = 'community/openjiuwen/review_refunds.py'
$cutoff = 'community/openjiuwen/review_cutoff.py'
$first = python -I -S -B -X utf8 $review example --scenario same --cap-minor 5000 --out .local/orders-old | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '先检查登记和导出' }
$finance = node community/openjiuwen/examples/finance_journal.mjs .local/finance-approval.json 2 4999 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '先检查财务方交件' }
$inputs = @('--folder', $first.folder, '--expect-report-sha256', $first.report_sha256, '--expect-journal-sha256', $finance.journal_sha256)
$pending = python -I -S -B -X utf8 $cutoff check @inputs --out .local/orders-pending | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $pending.reasons -notcontains 'JOURNAL_REQUIRED') { throw '检查缺件结果' }
$checked = python -I -S -B -X utf8 $cutoff check @inputs --journal $finance.journal --out .local/orders-checked | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $checked.journal_totals[0].excess_minor -ne 1) { throw '检查审批差额' }
$checked | Select-Object html, report_sha256, journal_sha256, audit_sha256
```

这一次旧表有两张回执，原调查无需复核。财务[独立程序](examples/finance_journal.mjs)不读取导出，也不导入 RunProof。先只收到预期指纹，会提示索取指定原件。再收到文件，流水与导出都相符，审批少 1 分。把 `4999` 换成 `5000`、使用新路径，结果会变成 0。不要改写已收到的材料。

`$first` 和 `$finance` 模拟两个保管人。实际交接要从各自可信渠道取得两个预期指纹，另保管 `audit_sha256`。缺指纹时先索取，不能拿待查文件自己计算的值证明来源。不要把客户资料或实际业务凭证放进练习。

### 独立导出方需要保留什么

只适用于**同一账本、同一账期、两次全量快照**。在财务方保留从 1 开始、只追加且不漏号的通知序列。每次生成快照时，在同一个一致性视图里记下最后一条序号。范围内的所有通知都应出现在导出中，包含完全相同的重发。适用的审批与请求在两次快照间保持不变。若是增量表、已去重的报表、审批中途变更或无法确认完整性，先向财务方索取对应口径的材料。不能按导出行数倒推截止位置。

[Node.js 示例](examples/finance_journal.mjs)导出 `saveJournal(file, data)`，只写一个新文件，返回 `journal` 和 `journal_sha256`。也可用其他语言直接生成 UTF-8 JSON，最多 256 KiB。以下为原始格式，`schema` 由示例函数填写。

```json
{
  "schema": "refund-notification-journal/v1",
  "ledger": "SHOP7",
  "window": "DAY1",
  "approval": {
    "reference": "APP7",
    "orders": [["ORDER7", "CNY", 4999]],
    "requests": [["Q1", "ORDER7", "CNY", 2500], ["Q2", "ORDER7", "CNY", 2500]]
  },
  "checkpoints": {
    "previous": {"revision": 1, "through": 2},
    "current": {"revision": 2, "through": 3}
  },
  "entries": [
    [1, "R1", "Q1", "ORDER7", "CNY", 2500],
    [2, "R2", "Q2", "ORDER7", "CNY", 2500],
    [3, "R1", "Q1", "ORDER7", "CNY", 2500]
  ]
}
```

- `ledger`、`window`、两版 `revision` 分别与已核验登记相符。`through` 为整数，可为 0。上次不晚于本期，本期等于流水最后序号。序号按财务方的**记载顺序**，与文件修改时间、导出行号、支付到账时间无关。
- `approval.reference` 是审批记录的代号。订单、请求与[登记格式](REFUND_REVIEW.md#登记和原件格式)一致。`entries` 每行依次为序号、回执、请求、订单、币种、整数最小单位金额。每张表至多 16 行。保留原顺序与原号。不得先过滤再重新编号。
- 在各自截止范围内逐个回执核对请求、订单、币种、金额和副本数。收到整份空表与缺文件分开处理。完全相同的副本无法确定丢的是哪一份。流水同号内容冲突时保留各行，不能挑一行作准。没有写入授权。

## 交给另一人复算

保留整个 `audit/`，包括 `registered/`、`audit.json`、`index.html` 以及已收到的 `journal.json`。从受信的相同源码版本取[原来七个文件](REFUND_REVIEW.md#交给另一人复算)，再加 [review_cutoff.py](review_cutoff.py)、[refund_cutoff.py](refund_cutoff.py)、[refund_cutoff_view.py](refund_cutoff_view.py)。保持 `packages/` 层级。接收人无需 Node.js、模型或 SDK。在包含十个核验文件和 `audit/` 的目录中执行。

```powershell
$report = (Read-Host '原调查的报告 SHA-256').Trim()
$journal = (Read-Host '财务方保留的流水 SHA-256').Trim()
$audit = (Read-Host '交接时保留的核对结果 SHA-256').Trim()
python -I -S -B -X utf8 review_cutoff.py verify --folder audit --expect-report-sha256 $report --expect-journal-sha256 $journal --expect-audit-sha256 $audit
```

复算核对两组原件、工具轨迹、结论和两个离线页面。退出 0 或 2 才打开对应页面查看。`WRONG_REPORT` 先查原调查，`WRONG_JOURNAL` 先查财务交件，`JOURNAL_SCOPE` 或 `JOURNAL_REVISION` 先核实账期和版次。`PAGE_MISMATCH` 或 `AUDIT_MISMATCH` 时保留收到的文件，重新索取可信原件。

[使用 openJiuwen 调度](../../docs/项目源文件/RUNBOOK.md#核对导出时的财务流水) · [实测与限制](../../docs/project/STAGE_CLOSEOUT.md#旧表少一笔该查谁) · [测试](../../ci/test_refund_cutoff.py)
