# 三笔退款只收到两份材料

**先看哪一笔缺了，再看哪一笔用错了回执。** 第 1 笔有记录，第 2 笔的两张表都抄了第 1 笔的回执，第 3 笔没有交表。三笔都是 25 元。按财务文件的份数或先后顺序，无法确定哪笔还需要查。

## 从保存的会话开始

使用[三笔连续退款](REFUND_ORIGIN.md#跑一次对照)的 `A follow`、`C sequence`、`B follow` 会话。已有会话就保留原目录 `$session` 和当时记下的 `$saved.manifest_sha256`，无需重新退款。新建会话时，只需执行到 `SESSION_SAVED` 检查通过。`$py` 是普通 CPython，`$sdkPy` 是[已检查的 openJiuwen 解释器](../项目源文件/RUNBOOK.md#准备-openjiuwen)。

在 Windows PowerShell 中用下面两段命令。第一段模拟发起方交来两份原工单、财务方提供两组登记材料。每次练习都用新目录。`2500` 是操作者给出的单笔练习上限，单位为分。

```powershell
$batchScope = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256,
                '--cap-minor', '2500')
$sample = & $py -E -S -B -X utf8 -m demo.refund_batch sample @batchScope --variant wrong --out .local/first-inbox
if ($LASTEXITCODE -ne 0) { throw "未能生成练习材料。$sample" }
$intake = $sample | ConvertFrom-Json
```

第二段故意把第 2 笔放在前面。openJiuwen 启动一次，每笔在新会话里调用工具。只做离线核对时，把 `--sdk-python $sdkPy` 换成 `--portable`。

```powershell
$items = @()
foreach ($record in $intake.items[1,0]) {
    $items += @('--item', $record.ticket, $record.ticket_sha256, $record.exports, $record.register_sha256)
}
$answer = & $py -E -S -B -X utf8 -m demo.refund_batch inspect @batchScope @items --sdk-python $sdkPy --out .local/first-check
if ($LASTEXITCODE -ne 2) { throw "预期有待查项，请检查输出。$answer" }
$checked = $answer | ConvertFrom-Json
$checked.counts
$checked.html
```

打开自己刚生成的 `index.html`。上方可按状态筛选，打印时会保留全部请求。

| 原会话 | 页面提示 | 接手人要做什么 |
| --- | --- | --- |
| 第 1 笔 | 未见差异 | 登记记录与原会话相符。客户是否到账仍需另查。 |
| 第 2 笔 | 需复查 | 点进回执归属，再打开原行。上次第 1 行和本期第 1、2 行都指向第 1 笔。单看两版表未见差异，回到归属页才能发现错用。保留原来转人工的决定，不能重发。 |
| 第 3 笔 | 未收到 | 当时已核实回滚。这次没有财务材料，也没调用对账工具。按请求代号索取未入账的确认。 |

**试着只改一个条件。** 换两个新目录，把 `wrong` 改为 `aligned`。第二笔的回执现在对了，但当时并没有读到它，仍须复查。改用 `missing` 会少一张本期表。这笔算已收，工具只查缺件。若把 `[1,0]` 换成 `[1,1]`，应在启动工具前拒绝第 2 份输入，原因是 `REPEATED_REQUEST`。这时返回 3，不会生成交接页。

## 换人复算整批

保留原会话的完整目录、清单指纹、核对上限和约定范围。把 `$checked.folder` 指向的整个 `handoff` 目录交给接收人。练习里先从自己的记录取指纹，模拟把下列核对条件单独交给另一班。

```powershell
$batchPin = $checked.batch_sha256
$expected = @()
foreach ($record in $checked.received) {
    $expected += @('--expected', $record.ticket_sha256, $record.register_sha256, $record.report_sha256)
}
$receivedFolder = $checked.folder
```

换目录或换机器时，用本机路径设置 `$receivedFolder`，更新 `$batchScope` 里的会话目录。保留独立取得的清单指纹与上限。用可信源码中的普通 Python 运行，不需安装 SDK。先核验，再打开收到的网页。

```powershell
$replay = & $py -E -S -B -X utf8 -m demo.refund_batch verify @batchScope @expected --folder $receivedFolder --expect-batch-sha256 $batchPin
if ($LASTEXITCODE -ne 2) { throw "预期仍保留待查项。$replay" }
$verified = $replay | ConvertFrom-Json
($verified | Format-List status, counts, calls | Out-String).Trim()
(Resolve-Path -LiteralPath $verified.html -ErrorAction Stop).Path
```

此例应得到 `REVIEW_REQUIRED`，总数 3，已收 2，未见差异 1，需复查 1，未收到 1。共 8 次财务工具调用。返回 2 表示核对完成且还有待办。返回 0 要求全部提交且逐笔未见差异。返回 3 表示输入或执行无效，不能采信输出。`input_number` 按交件顺序从 1 开始计数，页面序号始终按原会话排序。

## 接入已有的登记表

跳过 `sample`，按收到的材料重复提供 `--item`。每组依次是[原工单](REFUND_ORIGIN.md#不记得第几笔时怎么接手)、工单指纹、[财务原表目录](../../community/openjiuwen/REFUND_REVIEW.md#由已有的导出程序登记原件)、登记表指纹。登记表必需。目录只允许 `register.json`、`previous.json`、`current.json`，缺少的导出按缺件处理。整批限同一场合成会话的 1 至 36 笔请求。每笔只收一组，补齐后用完整的已收清单和新输出目录重查。

工单指纹找发起人确认，登记指纹找财务保管人确认。报告指纹和整批指纹应当从核对时单独保存的记录取得。仅从待核对文件重新计算无法证明来源。若双方另有账本与账期约定，给两端的 `$batchScope` 同时加入 `--ledger` 和 `--window`。各笔独立检查上限，不把多次演练相加当作同一订单的实际退款。这里只核对材料，不确认签发人身份或授权写入。
