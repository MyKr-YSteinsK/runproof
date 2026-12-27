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

**同一保存出现多份不同快照时，工单只记录各自的指纹。** 批次或跨包清单出现 `CONFIG_ORIGINALS_REQUIRED` 时，按标出的位置找出原工单和快照。两次收到同一份文件不会产生新的读回。若工单本身有多次采集，用[全部原件核对](INVESTIGATION.md#对接已有证据)。若两份工单各自只含一次采集，回到[连续核对同一笔配置保存](../项目源文件/RUNBOOK.md#连续核对同一笔配置保存)比较原件。单笔复核不会修改既有交接包。保留旧包，若其记录与现行重算不一致，用原始工单另行整理，别沿用旧的通过标记。

## 查漏单和跨包冲突

**清单内的文件全到，也可能漏了一笔请求。** 交班时需要两种不同的清单。工单清单 `register.json` 记录每包应交哪些文件。上游清单 `roster.json` 记录最初应查哪些来源。后者要从已知的原始会话、保存意图和快照生成，另行提供指纹。若只按收到的材料倒推范围，双方都漏掉的请求仍会看不见。

在「多笔交接」展开「对照上游清单，检查漏单和跨包冲突」，点「试试分包样例」。样例使用独立的合成配置证据。点「核对当前包」可返回自己的材料。

| 选择 | 来源对应数 | 下一步 |
| --- | --- | --- |
| 只收保存包 | 1/2 | 这几包没有登记第二份快照。向交班人核对范围，不能认定它在传输中丢失。 |
| 已登记但未收到 | 1/2 | 第二包第 1 份的指纹恰好对应所缺工单。按 `2.1` 索取原件。 |
| 同版本换单 | 1/2 | 收到两份，但另一笔保存的版本恰好一样。单独查清范围外的请求。 |
| 两包都收到 | 2/2 | 两包单独看都没有待查项，合并后新增 1 笔。第一包说已提交至 v2，第二包说已回滚至 v1。展开两个状态和一条回执，保留双方证据，暂停写入。 |

`2.1.1.state` 表示第 2 包、第 1 份工单、第 1 版的事务状态。点开可查看原字段并取回原工单。收到修订时也查旧版，只有前缀完全相同才接续原历史。同号不同来源、缺少上游引用和范围外请求分别标明。遇到指纹无法归属的缺件（`UNLOCATED`），先取回缺件，不能断定某笔从未登记。相同副本不能补足其他缺口。

**核对自己的合成材料**　通过「收发文件 → 复核交接包」打开第一包。选择上游清单并填写指纹，按需再加 1 至 3 包，每包填写交接包和工单清单的两枚指纹。同一张工单清单的两次交付应先补齐，不能重复登记。网页单次请求含封装最多 540,000 字节。超出时用下方终端命令。

**换环境复核**　展开「保存本次对账并用 Python 复核」，下载上游清单、各包和对账结果。放到可信源码目录的 `.local/received` 下，保留下载名，先核对独立保存的指纹。复制并运行命令，或把开头的 `python` 换为 PowerShell 的 `& $py`。它只读文件，逐字节核对下载结果。检查 `record_matches` 后还要读 `covered`（来源是否齐全）和 `pending`（多少笔业务待查）。本例来源齐全，仍有 1 笔待查。只有原会话或配置文件的持有人才能继续重建来源。

## 找出两笔一分钱差额

在默认交接样例上方点「换个练习，找出两笔 1 分钱差额」，再点「找出有回执的回滚记录」。这个练习用 17 份工单表示 10 笔合成请求。首轮规则标出 7 笔，但每笔都漏了部分依据。试试两个按钮。

| 补查范围 | 读了多少 | 看哪笔 |
| --- | --- | --- |
| 只补查有多份工单的警示 | 多读 6 次、51 个字段，6 条警示依据齐全 | Q1 有两份工单，原请求 15.00 元，回执 15.01 元。Q14 只有一份工单，被跳过了。 |
| 补查所有警示 | 多读 7 次、55 个字段，7 条警示依据齐全 | 点 Q14 查看原请求 20.00 元和回执 20.01 元。Q15 列出撤掉的多余引用，首轮记录仍然可见。 |

**警示解释清楚了，业务仍有 9 笔待查。** 点没有警示的 Q7 和 Q8。前者只找到其他请求的回执，后者未确认事务结果。两笔都要交回业务负责人。补查仅给建议端本笔当前工单的脱敏观察，每条警示最多补读一次。超过 96 个字段或 12,000 字节保留首轮建议。不会传入标准答案或业务裁决。网页使用本地只读规则，实际 openJiuwen 工具可按下文单独验证。

点首轮警示、补查结果或答卷中的遗漏项，页面会清除筛选并定位到对应的证据组。若看到「需核对另一笔请求」，优先显示两边共用的依据。展开两份工单的回执行。先对回执号，再对请求号和金额。例如，一笔 45 元退款和一笔 5 元退款用了同一回执号，补查工具只能查看其中一笔。持有两份材料的人可以对照两行原文。两笔都保留待查，先请业务负责人确认回执归属，勿重发退款。

「保存两轮结果并用 Python 复核」下载本包和补查记录。按上方相同办法运行只读核对。两种范围的记录不能互换。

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

### 从原件核对两包

以下命令自带合成原件。单独的保存和回滚没有待查项，合并后预期 `covered=True`、`new_holds=1`、`pending=1`，退出 2。用 `--verify` 从保存意图和两份快照重建上游清单，预期仍有 1 笔待查。

```powershell
$desk = ".local/roster-" + [guid]::NewGuid().ToString("N")
$r = & $py -E -S -B -X utf8 -m demo.shift roster-example --out $desk | ConvertFrom-Json
$book = @("$desk/roster.json", $r.roster_sha256)
$x = $r.files | Where-Object name -eq "saved"
$y = $r.files | Where-Object name -eq "rollback"
$one = @("--batch", "$desk/saved.json", $x.batch_sha256, "--register-pin", $x.register_sha256)
$two = @("--also", "$desk/rollback.json", $y.batch_sha256, $y.register_sha256)
$joint = & $py -E -S -B -X utf8 -m demo.shift reconcile --roster @book @one @two | ConvertFrom-Json
$joint | Select-Object status, covered, new_holds, pending
$joint.cases.findings | Format-Table code, at
$committed = @("--config", "$desk/intent.json", $r.intent_sha256, "$desk/committed-snapshot.json", $r.'committed-snapshot_sha256')
$rolledBack = @("--config", "$desk/intent.json", $r.intent_sha256, "$desk/rollback-snapshot.json", $r.'rollback-snapshot_sha256')
& $py -E -S -B -X utf8 -m demo.shift roster @committed @rolledBack --verify @book
```

把 `--verify @book` 换成 `--out "$desk/new"` 可生成清单和按容量拆开的标准包。使用[已有合成原件](INVESTIGATION.md#对接已有证据)时，可加一次 `--session 会话目录 清单指纹`，读取整次退款会话（最多 36 轮）。最多指定 24 组 `--config`。只给意图文件和指纹时不推测保存结果。上游清单保持固定顺序。交接包可乱序，每加一包用一组 `--also 文件路径 包指纹 工单清单指纹`。保管好输出目录的 `receipt.json`。

### 用命令行核对补查

```powershell
$lab = ".local/flags-" + [guid]::NewGuid().ToString("N")
$f = & $py -E -S -B -X utf8 -m demo.shift review-example --out $lab | ConvertFrom-Json
$pack = @("--batch", "$lab/batch.json", $f.batch_sha256, "--register-pin", $f.register_sha256)
foreach ($view in @("related", "all")) {
    $audit = & $py -E -S -B -X utf8 -m demo.shift audit @pack --follow-up $view --out "$lab/$view" | ConvertFrom-Json
    & $py -E -S -B -X utf8 -m demo.shift audit @pack --follow-up $view --verify "$lab/$view/audit.json" $audit.audit_sha256
}
```

两次复核都应返回 `record_matches=true`、`pending=9`，退出 2。查看 `followup.complete` 从 6 变为 7，并核对 `silent_holds` 仍包含 Q7、Q8。省略 `--follow-up` 只看首轮。实际框架检查用 `--sdk-python $sdkPy` 和新的 `--out`，保留独立运行记录。`audit --verify` 只核对离线规则文件。

**复核边界**　上游清单不能发现原始输入本身没有提供的请求。文件匹配不认证签发人。跨设备操作和真人首用仍需另外验证。

## 按笔索取证据与核对补件

打开「多笔交接」的十笔练习，再展开「按笔索取证据与核对补件」。勾选 Q7 和 Q8。索取单只列出工单位置、所需证据类别及原批次和清单指纹。Q7 指向自己的回执缺口，Q8 指向事务状态。把索取单文件发给保管人，另行确认它的 SHA-256。保管人需要持有对应批次或能从可信渠道找到相应工单。

收到修订后，在原交接包内选择索取单及其可信指纹，再选工单并填各自的指纹。核对器要求修订保留旧版全部内容，且补到所索取的证据。错交同额回执或仅增加无关回执时拒绝接收。可以一次交回一份，也可以同时交回多份。单包接受后会另生成清单指纹。从当前包继续时重新核对剩余缺口。已有缺件要先收齐，原包满了可以[另存补件包](#原包满了以后分包交接)。

正确回执与事务结果能让示例从 9 笔待查减到 7 笔。如果新回执号恰好与另外一笔共用，待查总数可能仍是 9。页面逐笔说明哪一笔已查明、哪一笔新增疑点。补件前的工单与修订历史随新包保存。

```powershell
$lab = ".local/shift-evidence-" + [guid]::NewGuid().ToString("N")
$f = & $py -E -S -B -X utf8 -m demo.shift review-example --out $lab | ConvertFrom-Json
$batch = @("--batch", "$lab/batch.json", $f.batch_sha256, "--register-pin", $f.register_sha256)
$q = & $py -E -S -B -X utf8 -m demo.shift request-evidence @batch --case Q7 --case Q8 --out "$lab/request" | ConvertFrom-Json
$ticket = Read-Host '匹配修订工单路径'
$ticketPin = Read-Host '修订工单 SHA-256'
& $py -E -S -B -X utf8 -m demo.shift accept-evidence @batch --request "$lab/request/request.json" $q.request_sha256 --ticket $ticket $ticketPin --out "$lab/revised"
$LASTEXITCODE
```

`--ticket` 可重复。新目录有交接包、清单和逐笔变化，退出 2 表示仍有待查，退出 3 表示输入被拒绝。

### 分别向保管人索取材料

生成索取单后，展开一条缺件，查看建议联系的人和该件所需的信息。点「复制这条补件说明」可单独带走工单位置、旧工单指纹和索取单指纹。需要给对方核对原请求时，经授权可「取回工单」，交付对应的一份工单。

| 需要补什么 | 建议请谁帮忙 | 交回什么 |
| --- | --- | --- |
| 一笔退款的回执 | 账务人员 | 核对工单里的请求号、订单和金额，找回属于这笔退款的回执。 |
| 登记原件 | 交班人或原件保管人 | 找回与说明中「登记原件 SHA-256」一致的导出文件。旧工单指纹用来核对要修订的是哪一版。 |
| 事务结果或配置保存回执 | 业务系统负责人 | 根据原请求只读查找事务结束记录，或找回同一请求、对象和版本的保存回执。 |

同一工单涉及多人时，先把材料交给同一位获授权的修订人。收到修订工单后，通过可信渠道另取它的指纹，把工单和原索取单放回「核对保管人交回的修订」。可以先收一份，再用已存进度续收，让先到的材料留在核对结果里。

终端可用 [`demo.investigate`](INVESTIGATION.md#只用普通-python) 只读创建修订。对照旧工单指纹，选 `run --source … --previous …` 接续已归属的来源，或用 `restore --ticket … --original …` 补回登记原件。之后仍用 `demo.shift` 和原索取单复算。复制的说明用来传达缺件，收件要用原索取单文件。

## 原包满了以后分包交接

打开已收齐的原包，按索取单选回传工单，点击「生成补件包并核对两包」。这一操作也适用于工单数量尚有位置、合计文件容量已经到上限的情况。原包和原索取单照常保存，修订进入补件包。页面同时列出两包的业务待查和索取单上仍缺的位置。比如 `1.7 → 2.1` 表示原包第 7 份接到补件包第 1 份。两份不同修订都指向原包同一个位置时，应先核对哪份是正确版本。

只收到一份修订时也可保存。当其他补件后来到达，用原包、索取单和上一班保存的补件包、核对记录[恢复旧进度](#从上一班的补件包继续收件)。

在「下载两包和核对记录」下载原包、索取单、补件包及复核记录。另行核实指纹后运行复制的 `demo.shift split-evidence` 命令。复核会重新从两包生成结果，并逐字节比对记录。退出 2 表示还有业务待查或索取位置未补齐。退出 3 表示资料未通过核对。

命令行收件可以沿用上文的变量。单个 `--ticket` 参数组也可重复传入。

```powershell
$checked = & $py -E -S -B -X utf8 -m demo.shift split-evidence @batch --request "$lab/request/request.json" $q.request_sha256 --ticket $ticket $ticketPin --out "$lab/split" | ConvertFrom-Json
$readback = & $py -E -S -B -X utf8 -m demo.shift split-evidence @batch --request "$lab/request/request.json" $q.request_sha256 --supplement "$lab/split/supplement.json" $checked.batches[1].batch $checked.batches[1].register --verify "$lab/split/split.json" $checked.record_sha256 | ConvertFrom-Json
$LASTEXITCODE
$readback.holds | Select-Object key, new_hold, findings, next | ConvertTo-Json -Depth 6
```

需要核对上游来源时，继续把原包和补件包交给「对照上游清单」或 `demo.shift reconcile`。先独立确认本次上游清单的范围。同一次配置保存的旧意图仍可在修订历史中找到，新增快照要能与更新后的上游清单对应。未经独立登记的材料单列，保留来源核对事项。

### 从上一班的补件包继续收件

打开同一份原交接包，选择原索取单，勾选「接续上一班已保存的补件」。填入交班人经可信渠道另行提供的旧记录 SHA-256，再选择上一班的候选文件。分散在不同目录或同名的文件可以分次加入，也可一次多选。

网页在本机先按指纹认旧核对记录，再用这份记录列明的指纹找旧补件包。缺一份就显示缺件用途和应找的完整指纹，可交给原保管人查找；如果连旧记录的可信指纹也没有，先从可信渠道取得。页面会分别列出未匹配的文件数和匹配文件的重复副本数。只有核验器用原包、索取单和旧补件包重算出相同的旧记录后，才能继续。

只想查看进度时，直接点「核对已存进度」。有新件时，只选本次收到的修订，再点「续收新件并重算」。例如，上一班已收到 `1.8`，这一班只交 `1.7`，系统保留 `1.8`，并将 `1.7` 标为本次首次收到。重复交来的同一文件只算一次。收到旧版或从另一版分出的修订时，按[同一工单两份修订](#同一工单收到两份修订)处理。

命令行可复用前面的 `$batch`、`$q` 和 `$checked`。这里的 `$checked` 是上一班保存部分补件时的输出。先把 `$old` 指向上一班的补件目录。新件与旧件的文件名可以不同，分别使用可信指纹核对。

```powershell
$old = "$lab/split"
$resume = @("--resume", "$old/supplement.json", "$old/split.json", $checked.record_sha256)
& $py -E -S -B -X utf8 -m demo.shift split-evidence @batch --request "$lab/request/request.json" $q.request_sha256 @resume --inspect-resume
& $py -E -S -B -X utf8 -m demo.shift split-evidence @batch --request "$lab/request/request.json" $q.request_sha256 @resume --ticket $ticket $ticketPin --out "$lab/next-shift"
$LASTEXITCODE
```

保存原记录和本班生成的补件包及记录。新的两包记录仍可用 `--supplement … --verify …` 独立核对。网页总请求与单包容量仍按现有上限，网页放不下时可使用终端。

旧件缺失或拿错时，终端退出 3。错误的 `input` 为 `prior_record` 时查核对记录，为 `prior_supplement` 时查补件包。用 `Get-FileHash -Algorithm SHA256 -LiteralPath` 对照候选文件的 `expected_sha256`。如提示旧记录与原包或索取单不符，请交班人核对整套材料。

如果把新下载的文件覆盖到了已选文件的位置，请重新选择文件并核对指纹。选入其他修订或更改旧记录指纹后，页面会清除上一次显示的核对结果。

### 同一工单收到两份修订

例如，上一班已收下一份包含账务状态的修订，另一位保管人仍从旧工单补回了登记的导出文件。勾选接续模式复算后，网页显示原工单位置、本次引发冲突的文件指纹，以及上一班已收的工单指纹。用「下载上一班已收工单」取回这份修订，保留两份材料。若两份修订都是本次收到，且上一班没收过这笔，核验器列出冲突的指纹，由保管人从原工单核对。

保管人核对新增材料后，沿已收工单追加一版。补回登记原件时，可用 [`demo.investigate restore`](INVESTIGATION.md#只用普通-python)，把下载件作为 `--ticket` 并使用显示的指纹，把登记的原始导出作为 `--original`。只选择这份新修订继续收件。若两份材料对业务结果的说法相反，保留双方并请业务负责人复核，暂缓再次执行。

命令行拒收时退出 3，`position` 指向原工单，`candidate_ticket_sha256s` 列出引发本次拒收的文件，`accepted_ticket_sha256` 指向旧补件包内已收工单。若其值为 `null`，上一班没有收过该位置的修订。用 `--inspect-resume` 复算旧记录，在 `positions` 用 `before` 找到对应的 `after` 位置。比如 `2.1` 表示旧补件包第一份工单。续接完成后仍可独立核对新记录与两包的原始字节。

### 从复核结果追到一笔待办

接班人需要原交接包、原索取单、补件包和核对记录。另行确认原包、原清单、索取单及核对记录指纹。按上面的步骤核对已存进度，再打开「逐笔核对待办」。先看新增疑点，或选之前就在待查名单里的请求。

例如，一份工单的状态显示已回滚，同一请求在另一份工单里仍有回执。展开该请求的「回滚记录与其他证据冲突」，分别看状态和回执行。位置 `1.2.1.row1` 指原包第 2 份工单第 1 版的第 1 行回执。开头为 `2` 的位置在补件包。每个引用可展开原字段，并按登记指纹下载工单。保留两边的证据，请业务负责人核对原交易，暂缓再次执行。

终端用上面的 `--verify` 重算四份文件，核对成功后在 `holds` 逐笔列出待查请求、证据位置和后续动作。退出 2 时，即使记录逐字节吻合或待查总数没变，也要逐笔看 `holds`，核对是否出现新的待查请求。

## 对照两次跨包对账

在工作台对上一班的清单和交接包复算成功后，点「保留为上一班对账」。保持工作台打开，核对本次所收材料，再点「和上一班对照」。原先成功与回滚各有一份证据时，旧待查是 1。只收成功包并换成只列它的新清单，本次单看是 0，接班后仍需核对是 1。展开保留的旧待办可查看双方证据位置。

只有旧来源、登记和已收原件都保留且本次范围完整，才会把证据支持的变化记为本地已查明。如果撤掉旧来源或原件，页面单列这次变化，并继续保留旧待办。改名、重新分包和相同副本不改变原件身份。

「下载两次材料并用 Python 复核」提供两次的原件及独立命令。使用 `demo.shift compare-coverage`，分别传 `--before-roster`、`--before-report`、`--before-batch` 和对应的 `--after-*`。两边各可指定 1 至 4 包。每枚指纹从可信渠道另行核对。附上 `--verify 变化文件 指纹` 可验证网页保存的结果。图表和报告反映收到的证据，无法认证保管人身份。
