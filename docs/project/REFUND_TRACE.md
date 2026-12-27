# 三份材料都说退对了，为什么还要查原单？

**第 1 笔和第 2 笔各退 25 元。查第 2 笔时，旧表、新表和财务流水都给出了第 1 笔的回执。** 三份材料互相一致。只有核对原会话，才能查出它们共同用错了哪张回执。只拿两张表回去查也有代价，接班人可能漏掉财务审批少的那一分钱。

如果手里是三格或六格超时对照，直接[用原场和指纹接手](REFUND_CASE.md#接手原场)。下文用另一种来源练习，即按实际交互顺序保存的连续会话。两种材料各自核对，不得拼接。

如果同事给了几份同名附件，先[根据发起登记核对原件](REFUND_COLLECTION.md)。只把核对相符的那份工单交给下游，仍向发起人独立确认工单指纹。

**English.** Start with the [three-turn session](REFUND_ORIGIN.md#跑一次对照). Check turn 2 with the PowerShell commands below, then switch the report to **English**. Compare a correct receipt, a receipt copied from turn 1 across all three records, and a one-fen approval gap. The original hold stands. These are separate after-close simulations, never additional refunds.

## 同一笔做三次对照

在 Windows 的可信源码根目录按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得普通 Python `$py` 和锁定版 `$sdkPy`。已有[三笔会话](REFUND_ORIGIN.md#跑一次对照)时，沿用它的 `$session` 和 `$saved.manifest_sha256`，无需再跑业务。没有会话时，按该页生成 A、C、B 三笔并保存，取得这两个值即可。

使用 PowerShell 7。原会话只读，每次将结果写到新目录。以下 `2500` 是操作者指定的练习门槛，单位为分。它与第 2 笔金额相同，方便只把审批减一分。

```powershell
$tool = @('-E', '-S', '-B', '-X', 'utf8', '-m', 'demo.refund_origin')
$request = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256,
             '--turn', '2', '--cap-minor', '2500')
$out = Join-Path '.local' ('receipt-' + [guid]::NewGuid().ToString('N'))
$trial = & $py @tool trace-example @request --other-turn 1 --sdk-python $sdkPy --out $out | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $trial.records.substituted.disputed_rows -ne 5) { throw '检查会话与对照单' }
$trial | Select-Object html, original_hold, refund_retries, trace_sha256
```

打开 `$trial.html` 的文件。两张表和流水都是练习生成的，保留各自的字节。三个例子使用同一笔原请求。

| 比较哪一项 | 财务材料说了什么 | 回到原会话后怎么处理 |
| --- | --- | --- |
| 01 原回执 | 两版导出和流水相符 | 第 2 笔自己的回执。它在会话结束后才查到，当时仍须停手转人工。 |
| 02 三份材料一起换回执 | 财务核对依旧通过 | 上次导出第 1 行、本期第 1、2 行及流水第 1、2 行都用了第 1 笔的回执。共 5 行、1 张回执。请财务核对原申请。 |
| 03 只减审批上限 | 回执正确，审批只有 24.99 元 | 按同号相同通知只计一次，登记的 25 元仍超出审批 0.01 元。请审批方核对。 |

点击各组的「查导出原行」「查流水与审批」或「查两份交接」。子页只处理财务材料。回到首页，展开「核对原始依据」，核对原事件、控制器裁决和三份交接的指纹。第 2 笔当时读不到结果，建议写配置，控制器已拒绝。退款重试为 0。

命令中的 `--sdk-python $sdkPy` 可以换成 `--portable`。前者每组让 openJiuwen 调用两件插件，共核对 6 步，后者只运行本机工具。两条路径都由主程序核对原始会话。练习不调用付费模型。只改变原请求的身份时，用第 1 笔作为目标、`--other-turn 2` 作为对照，可观察当时已经核实的情形。已回滚的第 3 笔没有自己的回执，不能用作替换样本。

## 换人重算练习

从可信渠道分别取得原会话目录和清单指纹、目标笔数、门槛、对照笔数、完整 `trace/` 和 `trace_sha256`。保持目录层级。重算只需同版源码和带 SQLite 的普通 Python。接着上面的练习运行时，可使用刚得到的值。

```powershell
$seen = & $py @tool verify-trace @request --other-turn 1 --folder $trial.folder --expect-trace-sha256 $trial.trace_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $seen.sdk_calls.Count -ne 0) { throw '检查原会话、对照笔数和交接指纹' }
$seen.records.short.finance.over_cap
```

重算时工具用原会话重新生成三组应收到的材料，再对照所交记录。`--other-turn` 只用于这样的合成对照。要查别人交来的独立记录，请用下一节。

## 接收整份合并记录

让发起人单独给出要查的请求、会话及清单指纹。可以用[发起方工单](REFUND_ORIGIN.md#不记得第几笔时怎么接手)和指纹替换 `--turn 2`，也可以用事件指纹或请求代号。外部账本及账期如已独立登记，另传 `--ledger` 和 `--window`。一份交接只能对应这一个请求。普通双单的 `split-example` 不能充当原会话中某一笔的交接。

从[双方保管人和接收人](../../community/openjiuwen/REFUND_COMBINED.md#独立复算双方记录)核实四枚指纹。保留完整的 `combined/`。不要相信随来件自行声明的预期值，也不要把它拆到只剩 `registered/`。下面用刚才的第 3 组模拟来件，演练如何接收一份确实超出审批的记录。

```powershell
$bundle = Join-Path $trial.folder 'short'
$pins = $trial.records.short.anchors
$expected = @('--expect-start-sha256', $pins.start, '--expect-home-sha256', $pins.home,
              '--expect-partner-sha256', $pins.partner, '--expect-combined-sha256', $pins.combined)
$dest = Join-Path '.local' ('received-' + [guid]::NewGuid().ToString('N'))
$received = & $py @tool trace @request --joint $bundle @expected --out $dest | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $received.records.received.finance.over_cap[0].excess_minor -ne 1) { throw '检查审批与来件' }
$received | Select-Object html, trace_sha256
$review = & $py @tool verify-trace @request @expected --folder $received.folder --expect-trace-sha256 $received.trace_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $review.sdk_calls.Count -ne 0) { throw '检查发起记录和整份交接' }
$review.records.received.finance
```

接收和复算都不需要 SDK。`trace/received/` 保留双方历史和全部原件，可独立按旧方法复核。`trace.json` 记录原决策和后来查出的差异。`original_hold` 表示当时没能确定结果。`finance.missing` 列出仍缺的原件，`finance.issues` 保留账目疑点，`disputes` 列出与会话不符的原行。任何一类仍需处理，都不能仅凭另一类没有疑点就结案。

## 出错时保留什么

- 退出 **0** 只表示在所给原件内未发现待查项，**2** 表示核验完成仍有待查项，**3** 表示输入或核验无效。请先看退出码，再使用结果。
- `WRONG_SESSION_TERMS` 先核对原工单、账本和账期、币种、金额、订单和操作者提供的门槛。不要从争议回执反推目标请求。
- `FINANCE_PINS_REQUIRED` 表示应向保管人取得完整的四枚指纹。`HOME_` 和 `PARTNER_` 分别指甲乙双方的来件。`TRACE_MISMATCH`、`TRACE_PAGE` 或 `SOURCE_CHANGED` 表示无法按原件重现或来件有变化。保留收到的版本和原指纹，向保管人取回完整副本，用新目录复查。
- 只计算明确交来的记录。原会话、财务记录和指纹仍需各自可信的来源。无法据此证明未交材料不存在、签发人身份、客户到账或任何写入权限。

[对照证据](STAGE_CLOSEOUT.md#三份材料共同用错回执) · [交接索引](../项目源文件/HANDOFF_INDEX.md#原退款与整份财务交接) · [核验测试](../../ci/test_refund_trace.py)
