# 多笔工单交接

**同一笔 35 元退款，工单 3 说已经记账，工单 7 却说已经回滚。** 两份文件各自都能复算。把它们放到同一张清单里，接班人才能看见冲突。此时要保留两份证据，找业务负责人核对原交易，不能重新退款。

## 先看两笔变化

从可信的源码目录[启动本地工作台](../项目源文件/RUNBOOK.md#本地-reference-agent)，进入 `/effectwitness/agent`，点「多笔交接」。也可以直接跳到[普通 Python 命令](#用普通-python-重算)。样本和导入文件仅限 RunProof 合成材料，无需模型密钥。

1. 先到 6 份，清单列了 8 份。点「查看缺件的完整指纹」可查工单 7、8。选 Q3 和 Q4，都是 35 元，记下请求号末尾的 **1652** 和 **B606**。
2. 点「补齐样例 7、8」，再点「有变化」。新旧两批都显示 3 笔待查，但名单变了。
3. 展开任意证据，查看原始字段，也可直接取回对应的整份工单。列表可按请求号、目标或回执号查找。

| 请求 | 补件前 | 新证据与处置 |
| --- | --- | --- |
| Q3 · 退款 35 元 | 账面从 0.20 元变为 35.20 元，有回执 | 工单 7 记录回滚，金额仍是 0.20 元。与工单 3 一并转人工，两份都保留。 |
| Q4 · 退款 35 元 | 其他请求的回执无法作证，缺登记原件 | 工单 8 第一版与工单 4 完全相同，第二版补回指定原件。可以确认系统记账，客户到账仍需支付方确认。 |
| Q1、Q2 | 回滚记录与回执冲突 | 原样保留[同题实验](INVESTIGATION.md#如何判断-agent-的价值)第 38、42 笔被拦截的模型提议，继续待查。 |
| Q5、Q6 | 配置保存后有了更新版本，另一笔退款明确回滚 | 均不变。记录保存版本与当前版本，回滚仅能结束本次效果调查。 |

## 自己收发工单

**交班人**在[单笔调查](INVESTIGATION.md#先看一笔)下载完整工单。点「多笔交接 → 收发文件 → 从工单新建清单」。核对文件和指纹，按选中顺序登记。点「保存清单和交接包」。清单只列应收的文件指纹，交接包内含已收原件和重算结果，二者都有自己的 SHA-256。通过另一个可信渠道告知接班人这两枚指纹。

**接班人**在「收发文件」里按手中材料选择操作。

| 材料 | 怎么做 |
| --- | --- |
| 收到清单和零散工单 | 选「凭清单收件」，填清单指纹，再选工单。文件可改名、可乱序。先收部分时保持待补，稍后选「补齐当前缺件」。 |
| 收到整包 | 选「复核交接包」，填两枚指纹，逐份重放工单。下载的单份文件可用[单笔检查](INVESTIGATION.md#只用普通-python)复算。 |
| 想比较两批 | 先打开后收到的交接包，再选「与先前交接包比较」。只接受相同清单或在原清单末尾追加的范围，先前已收原件都必须还在。 |
| 收到未登记工单 | 先核实来源。交班人收齐旧清单后可选「登记新增工单」，再单独发新指纹。补旧缺件不能夹带新文件。 |

每批最多 24 份工单，工单总输入上限 160 KiB，整包 240 KiB。相同文件只登记一次，工单内的重复行原样保留。登记位置不代表发生时间。退款与配置分开按请求号汇总。只有完整保留先前各版原文的后续修订才接续原工单。互相冲突的独立材料、不同修订分支、共用回执和错放的相反读回都要复核。业务未查明时不得按多数意见、文件名或上传先后决定重发。

## 独立填表

原持有人在「复查回滚建议与证据引用」中点「找出有回执的回滚记录」。本地规则先读事务结果，遇到回滚才查同请求的回执位置。没有警示的请求仍按原工单处理。若还有其他问题，会列出漏掉的疑点与位置。

1. 下载核对表，另行保存核对表 SHA-256。表中用代号代替标识和上游指纹，保留合成金额、版本和原建议。它没有原工单、模型计量或标准答案。
2. 核对人从首页「只填核对表」进入，用单独收到的核对表指纹打开。逐笔选结论、疑点和必要的依据。可以保存自己的草稿，下次选同一份核对表和草稿。答卷只在浏览器里生成。
3. 例如 Q1 的事务记录写着已回滚，工单 1 第 1 版第 1 行却有该请求的回执。选择「暂停，转人工核对」和「回滚记录与其他证据冲突」，引用 `1.1.state` 和 `1.1.row1`。Q3 还要说明两份记录的事务结果互相矛盾。
4. 原持有人用「复查回滚建议与证据引用」打开填好的答卷。核对结果会指出漏引、错引、漏答或处置不符。更换批次后须重做核对。答对只说明建议与材料相符，不能解除业务待办。

Agent 可用答卷模板，按 `case` 填写 `status`、`findings`、`citations`。可选值见核对表的 `allowed_status`、`allowed_findings`，位置见 `facts`。保留原 `batch_sha256` 和 `missing`。无疑点时 `findings` 为空。引用应恰好覆盖核验规则要求的位置，整表全选也会被拒绝。

## 用普通 Python 重算

在源码根目录打开 PowerShell，按[运行环境](../项目源文件/RUNBOOK.md#环境)选好 `$py`。例子每次使用新目录，返回值 0 表示登记范围内核对完成，2 表示仍缺件、待查或答卷有误，3 表示输入被拒绝。示例预期返回 **2**。

```powershell
$dir = ".local/shift-" + [guid]::NewGuid().ToString("N")
$s = & $py -E -S -B -X utf8 -m demo.shift example --out $dir | ConvertFrom-Json
$s | Select-Object registered, pending, status, register_sha256, batch_sha256
$s.changes.cases | Format-Table key, change, from, to
$scope = $s.register_sha256
$batch = @("--batch", "$dir/batch.json", $s.batch_sha256, "--register-pin", $scope)
& $py -E -S -B -X utf8 -m demo.shift check @batch
& $py -E -S -B -X utf8 -m demo.shift extract @batch --out "$dir/received"
```

同一批材料分两次交付。补齐后核对两份交接包的指纹，预期相等。

```powershell
$parts = 6..1 | ForEach-Object { "$dir/0$_.ticket.json" }
$a = & $py -E -S -B -X utf8 -m demo.shift receive --register "$dir/register.json" $scope --files @parts --out "$dir/a" | ConvertFrom-Json
$b = & $py -E -S -B -X utf8 -m demo.shift supply --batch "$dir/a/batch.json" $a.batch_sha256 --register-pin $scope --files "$dir/08.ticket.json" "$dir/07.ticket.json" --out "$dir/b" | ConvertFrom-Json
$a.missing
$b.batch_sha256 -eq $s.batch_sha256
```

用 `demo.shift worksheet @batch --out "$dir/review"` 导出核对表与答卷模板。用 `demo.shift grade @batch --reply 文件路径 文件指纹` 复核。使用自己的工单时，`demo.shift send` 和 `extend` 可重复传 `--ticket 文件路径 文件指纹`。所有命令均在 `& $py -E -S -B -X utf8 -m` 后执行，完整参数见 `demo.shift --help`。

```powershell
& $py -E -S -B -X utf8 -m demo.shift audit @batch --out "$dir/rule"
& $py -E -S -B -X utf8 -m unittest -v ci.test_shift_matrix
```

如已[核对 Windows 版 openJiuwen 环境](../项目源文件/RUNBOOK.md#准备-openjiuwen)，可另跑 `& $py -E -S -B -X utf8 -m demo.shift audit @batch --out "$dir/sdk" --sdk-python $sdkPy`。该模式用实际 SDK 工具执行同一条只读规则，不调用付费模型。

**复核边界**　清单只能说明交班人登记了哪些文件。它无法证明登记前没有漏报，也不证明签发者身份。若工单来自退款会话或配置快照，仍应[与上游原件比对](INVESTIGATION.md#对接已有证据)。跨设备操作和真人首用仍需另外验证。
