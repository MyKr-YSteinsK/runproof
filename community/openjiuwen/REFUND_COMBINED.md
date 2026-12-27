# 分开收到的材料，合起来能查出什么？

甲方收到了两次退款导出，两版里同一张回执都指向同一份申请。乙方拿到独立保留的财务流水，按审批算也是 50 元。两边都还在等原件。**对到回执 R1 才发现，导出表写的是申请 Q2，流水记的却是 Q1。** 两笔退款金额相同，只对总数很容易漏掉。

**English quick start.** From a trusted checkout, run the two commands below with CPython 3.11 or 3.12. The first returns 2, the second 0. Open each `combined/index.html` and select **English**. Two exports agree with each other but link receipts to the wrong requests in the first case. The second case keeps the same journal and corrects only those links. This checks supplied records, not customer settlement.

## 只改请求号

两个例子均在源码根目录运行。只需普通 Python 和仓库里的两个插件包。每次使用新目录。

```sh
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py split-example --scenario swapped --out .local/refund-split
python -I -S -B -X utf8 community/openjiuwen/review_cutoff.py split-example --scenario same --out .local/refund-same
```

1. 打开 `.local/refund-split/combined/index.html`。查看「甲方原记录」和「乙方原记录」。两人原先看到的都是缺件，尚未发现错行。
2. 回到合并核对页。两版导出中 R1 都写 Q2，R2 都写 Q1。流水显示相反的对应关系。旧表 2 行、本期 3 行都要复查。本期 R1 有两份相同的通知，**5 行差异只涉及 2 个回执号**。点击「查看两版导出和流水原行」核对行号及金额。找导出方和财务方确认哪份记录有误。
3. 打开 `.local/refund-same/combined/index.html`。金额、回执号和流水原件相同，导出表将 R1 对应到 Q1、R2 对应到 Q2。现在范围内未见差异。登记中原表的指纹随字节更新，因此这是一次新的对照调查。

退出 **0** 表示所核对的材料相符，**2** 表示仍缺原件或账目待核，**3** 表示交件、输入或核验无效。`differing_rows` 只数导出与已知流水之间字段不同的原行。它不统计漏行、同号冲突和超额。即使为 0，也要看 `remaining` 和 `issues`。

若这份交接对应一笔已保全的合成退款，[把整份记录查回原会话](../../docs/project/REFUND_TRACE.md#接收整份合并记录)。两张表和流水可能一致地引用别笔回执。请保留四枚指纹及完整目录。独立的两笔示例不具备单笔原会话的身份。

## 从两份现有进度接手

先核实双方各自的[交接记录](REFUND_PROGRESS.md#换人复核)和起点。甲方作为接收方。两边各有整个 `progress/` 目录、各自另存的进度指纹，并且引用同一份最初调查。用可信渠道取三枚指纹。**不要用交来的文件自行生成预期值。**

下面的 PowerShell 示例可接着第一条练习运行。它用练习刚保存的回执模拟已独立保留的指纹，供熟悉命令。接手其他人的文件时换成经核实的值和各自的目录。

```powershell
$tool = 'community/openjiuwen/review_cutoff.py'
$sample = Get-Content -Raw .local/refund-split/run.json | ConvertFrom-Json
$homePath = Join-Path $sample.folder 'home'
$partner = Join-Path $sample.folder 'partner'
$inputs = @('--home', $homePath, $sample.home_sha256, '--partner', $partner, $sample.partner_sha256,
            '--expect-start-sha256', $sample.start_sha256)
$out = Join-Path '.local' ('joint-' + [guid]::NewGuid().ToString('N'))
$pair = python -I -S -B -X utf8 $tool combine @inputs --out $out | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $pair.differing_rows -ne 5) { throw '请检查两边的原件' }
$pair | Select-Object html, added, shared, remaining, new_issues, combined_sha256
```

`added` 是甲方原来没有、这次从乙方收到的原件。`shared` 是双方都有的原件，按原始字节只计一次。`new_issues` 只列出双方原先都没看到的疑点类型，全部疑点见 `issues`。没有新材料时复核双方历史，甲方进度保持不变。原件相同但收件顺序不同时，仍保留各自的原记录。

| 交件中的位置 | 接手人怎样用 |
| --- | --- |
| `combined/home/`、`combined/partner/` | 甲乙最初提交的两份记录。各自的页面、原件、补件与结论均可独立复核。 |
| `combined/combined.json` 和 `combined/index.html` | 两边分别看到了什么，合起来首次查出了什么。交给下一位复算时保留整个 `combined/`，另存 `combined_sha256`。 |
| `combined/progress/` | 从甲方进度补入原来缺的材料。仍有缺件可[继续补交](REFUND_PROGRESS.md#再交审批流水)，沿用 `start_sha256` 和新的 `progress_sha256`。只转交这一份会缺少乙方原先的收件经过。 |

## 独立复算双方记录

从可信的同版源码取得[分次收件的十二个文件](REFUND_PROGRESS.md#换人复核)，再取 [refund_combined.py](refund_combined.py) 和 [refund_combined_view.py](refund_combined_view.py)，保持 `packages/` 层级。无需 SDK、模型或原业务服务。接着上面的练习运行。独立收件时让 `$tool` 指向可信工具目录内的 `review_cutoff.py`，传入完整目录和另存的四枚指纹。

```powershell
$anchors = @('--expect-start-sha256', $sample.start_sha256, '--expect-home-sha256', $sample.home_sha256,
             '--expect-partner-sha256', $sample.partner_sha256, '--expect-combined-sha256', $pair.combined_sha256)
$seen = python -I -S -B -X utf8 $tool verify-combined --folder $pair.folder @anchors | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $seen.audit_sha256 -ne $sample.audit_sha256) { throw '检查原始交班和合并结果' }
$seen | Select-Object html, issues, differing_rows, audit_sha256
```

- `HOME_` 或 `PARTNER_` 开头的错误分别指向甲方或乙方。`WRONG_PROGRESS` 先核对来件和那一侧保留的指纹，`WRONG_AUDIT` 先查起点和每步原调查。`AUDIT_MISMATCH` 可能是记录称收到流水，实际却拿不到对应字节。
- `RESULT_` 指接收后的进度。`COMBINED_MISMATCH` 或 `COMBINED_PAGE` 表示无法按两份原记录重现合并结果或页面。保留来件，向保管人索取完整原件，不要手动修改报告。
- 两边交来的记录相同、互相包含或可以接续，都不能单凭这一点证明实际收件时间、材料签发人和覆盖范围。只检查明确提供的两份记录，不能发现未提交的第三份。核对结果没有重试退款或写入权限。

[让 openJiuwen 核对新增原件](../../docs/项目源文件/RUNBOOK.md#合并核对两份交接) · [49 种配对与限制](../../docs/project/STAGE_CLOSEOUT.md#两人分开收件后才发现的错配) · [自动回归](../../ci/test_refund_combined.py)
