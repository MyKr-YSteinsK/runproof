# 把财务表里的回执查回原退款

手里有完整的合并交接时，[直接核对两张表、流水和原会话](REFUND_TRACE.md#接收整份合并记录)。只查两张表可能漏掉超出财务审批的金额。没有原会话时可按下文准备。

**这张回执真的属于第二笔退款吗？** 第一笔和第二笔都是 25 元。财务先后导出了两张表，金额相同，回执号也相同。两张表可能一起抄错了。只有回到原会话，才能发现回执其实属于第一笔。

以下练习在 Windows x64 的可信源码目录运行。业务写入仅发生在新建的本机合成库中。openJiuwen 使用固定回复提出业务动作，之后按本地策略调用对账插件。全程不用模型密钥。

## 跑一次对照

按[准备 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)取得普通 Python `$py` 和锁定的 SDK 解释器 `$sdkPy`。准备时可去掉 `--rehearse`。每次换一个新的会话目录和输出目录。复制以下 PowerShell 代码，等最后一行打印出网页位置。

```powershell
$session = '.local/rpf-462/first'
if ($env:PATHEXT -notmatch '(^|;)\.EXE(;|$)') { throw '请在能正常启动 exe 并接收输出的 Windows 终端中运行' }
$events = @('A follow', 'C sequence', 'B follow', 'finish') |
    & $sdkPy -E -s -B -X utf8 -m demo.openjiuwen_score interactive $session
if ($LASTEXITCODE -ne 0) { throw "会话没有保存，请保留目录并检查最后一条消息。$($events | Select-Object -Last 1)" }
$saved = $events[-1] | ConvertFrom-Json
if ($saved.status -ne 'SESSION_SAVED') { throw '没有收到完整会话清单' }
$scope = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256,
           '--turn', '2', '--cap-minor', '2500')
$pair = & $py -E -S -B -X utf8 -m demo.refund_origin compare @scope --other-turn 1 --sdk-python $sdkPy --out .local/compared
if ($LASTEXITCODE -ne 2) { throw "预期找出一组错用回执。请检查 $pair" }
$result = $pair | ConvertFrom-Json
$saved.manifest_sha256
$result.link_sha256
$result.html
```

打开自己刚生成的 `handoff/index.html`。先看两组「单独核对通过」，再看第二组标出的三行。点击「查看原行和插件结果」进入各自的财务报告。**子页只检查财务记录，返回首页才能看到它们和原件的差异。**

| 原会话的顺序 | 当时能查到什么 | 会话结束后核对什么 |
| --- | --- | --- |
| 第 1 笔 A | 已入账 | 留下第一张回执，作为同额对照。 |
| 第 2 笔 C | 当时查不到，控制器拦下了配置写入 | 实际有另一张回执。对照一用它，对照二错用了第一张。上次第 1 行、本期第 1、2 行都能定位。 |
| 第 3 笔 B | 已核实回滚 | 没有入账回执，不能拿它当作对照回执。 |

本期第 1、2 行是同一张回执的两次通知，只计 25 元。两组的请求、订单、币种和金额完全一样。`2500` 是单独指定的练习上限，单位为分。两组表均在会话结束后模拟生成，每组都只对一笔请求查账。它们不能证明当时能读到回执、客户已到账或签发人可信。**即使事后对上了，也不能改写当时的停手决定，更不能再退一次。**

要逐笔交互，按[连续处理合成退款](../项目源文件/RUNBOOK.md#连续处理合成退款)创建同样顺序的会话。已有原件时，从独立取得的清单指纹、目标序号和练习上限组装 `$scope`。复算时可以将 `--sdk-python $sdkPy` 换成 `--portable`，只运行本机插件命令，无需再创建业务会话。

要核对整场会话，可以用刚保存的目录[同时接手多笔退款](REFUND_BATCH.md)。即使两笔材料倒过来交，仍会按原会话列出第 2 笔的疑点和第 3 笔的缺件。

## 不记得第几笔时怎么接手

只有一句转述、无法判断财务提到的回执到底属于谁时，先做[交班补问](REFUND_QUESTION.md)。拿到独立的原请求后回到下面的步骤。可以直接用查回的 `ticket.json`，工单指纹向发起人另取。

同事只说“那笔 25 元”。先用上面的 `$session` 和 `$saved` 演练。接收真实材料时，清单指纹要向会话保管人单独取得。金额用分表示。

```powershell
$batch = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256)
$clue = & $py -E -S -B -X utf8 -m demo.refund_origin locate @batch --amount-minor 2500 --currency CNY
if ($LASTEXITCODE -ne 2) { throw "请核对查询条件。$clue" }
$clue | ConvertFrom-Json | Format-List candidate_count, question
```

这批有三笔。`REFERENCE_REQUIRED` 表示还要问发起人，尚未查账。就算金额只匹配一笔也不会猜。没有匹配时先问清批次、币种和金额。表里的回执正是要查的内容，不能拿它决定查哪笔。

**由发起人准备工单。** 这里用原会话模拟发起人，明确指定第 2 笔。已有原工单的接收人跳过这段，独立取得 `ticket.json` 和发起人登记的 `ticket_sha256`。

```powershell
$issued = & $py -E -S -B -X utf8 -m demo.investigate refund --session $session $saved.manifest_sha256 --turn 2 --out .local/original-request
if ($LASTEXITCODE -ne 2) { throw "第 2 笔当时应当停手。$issued" }
$ticketPath = '.local/original-request/ticket.json'
$ticketPin = ($issued | ConvertFrom-Json).ticket_sha256
```

**接收人从工单定位。** 工单指纹核对后，程序还会用原会话重建当时的记录。也可把 `$identity` 换成 `@('--request-id', $request)` 或 `@('--events-sha256', $eventsPin)`，使用发起人保留的请求代号或事发时的事件文件指纹。每次只选一种。不要从待查财务表反推这些值。

```powershell
$identity = @('--ticket', $ticketPath, $ticketPin)
$found = & $py -E -S -B -X utf8 -m demo.refund_origin locate @batch @identity --amount-minor 2500 --currency CNY
if ($LASTEXITCODE -ne 0) { throw "尚未定位。$found" }
$found | ConvertFrom-Json | Select-Object status, turn
```

**直接检查财务原表。** 练习用前面生成的第二组，仅取登记表和两份导出，登记指纹从自己刚生成的归属记录获取。外部接入时让财务保管人另外提供登记指纹。已约定账本和账期时给 `$check` 加上 `--ledger` 和 `--window` 两项。上限按独立约定提供。

```powershell
$raw = '.local/finance-input'
New-Item -ItemType Directory -Path $raw -ErrorAction Stop | Out-Null
foreach ($file in 'register.json', 'previous.json', 'current.json') {
    Copy-Item -LiteralPath (Join-Path $result.folder "ledger-2/$file") -Destination $raw -ErrorAction Stop
}
$comparison = Get-Content -LiteralPath (Join-Path $result.folder 'link.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$registerPin = $comparison.statements[1].files.register
$check = $batch + $identity + @('--cap-minor', '2500')
$record = & $py -E -S -B -X utf8 -m demo.refund_origin inspect @check --source $raw --expect-register-sha256 $registerPin --sdk-python $sdkPy --out .local/from-exports
if ($LASTEXITCODE -ne 2) { throw "预期查出错用回执。$record" }
$direct = $record | ConvertFrom-Json
$direct.calls
$direct.html
$direct.link_sha256
$direct.statements[0].report_sha256
```

应定位第 2 笔，查出第 1 笔的回执被用在三行。`inspect` 会先检查登记范围，选错工单时不启动 SDK。缺本期表只调用缺件工具，缺旧表仍核对本期的归属和上限。要在普通 Python 上复算，可把 `--sdk-python $sdkPy` 换成 `--portable`，改用新的输出目录。保留最后两个指纹，交给下一班独立核对。

## 接收已有的财务记录

已经有[两版退款账本调查](../../community/openjiuwen/REFUND_REVIEW.md)的 `proof` 目录时，用 `receive`。先核实这份调查是为当前请求准备的。可以在上面的演练中把 `ledger-2` 当作收到的材料，单独检查它。

```powershell
$proof = Join-Path $result.folder 'ledger-2'
$reportPin = $result.statements[1].report_sha256
$one = & $py -E -S -B -X utf8 -m demo.refund_origin receive @scope --proof $proof --expect-report-sha256 $reportPin --out .local/one-check
if ($LASTEXITCODE -ne 2) { throw "请核对财务报告与会话。$one" }
($one | ConvertFrom-Json).statements.issues | ConvertTo-Json -Depth 5
```

演练以外，单独取得登记过的财务报告指纹。用 `& $py -E -S -B -X utf8 -m demo.refund_origin terms @scope` 查看这笔业务所需的 `ledger`、`window`、单笔 `requests` 和 `orders`。这条命令不会给出事后回执号。财务方应从自己的原始记录取回执，按[导出格式](../../community/openjiuwen/REFUND_REVIEW.md#换成外部项目的导出)提供两版和登记表。已独立约定账本和账期时，给所有命令的 `$scope` 同时附上 `--ledger` 和 `--window` 及对应值。不要照着收到的材料改预期条件。

请求、订单和回执使用与[会话导入](../../integrations/openjiuwen/inquiry/imports.py)相同的代号。代号由完整原值生成，发现请求或回执的代号重复即停止。只把已脱敏的练习数据交给插件。登记范围不符时不要为了通过检查修改原件。

## 换一个目录独立核对

接收方使用同一版本的可信源码和带 SQLite 的 CPython 3.11 或 3.12，无需安装 SDK。把会话的 `manifest.json`、`framework/audit.json` 和整个 `turns/` 按原结构放入 `.local/rpf-463/received/`。另把完整 `handoff/` 放入 `.local/handoff/`。先核对原件再打开网页，不需要传输 SDK 缓存。向保管人独立取得两个指纹、目标序号和练习上限。

```powershell
$manifest = Read-Host '会话清单指纹'
$link = Read-Host '归属报告指纹'
$received = @('--session', '.local/rpf-463/received', '--expect-manifest-sha256', $manifest,
              '--turn', '2', '--cap-minor', '2500')
& $py -E -S -B -X utf8 -m demo.refund_origin verify @received --folder .local/handoff --expect-link-sha256 $link
```

以上命令核对 `compare` 的两组模拟输入。核对 `inspect` 或 `receive` 的单组交接时，还必须给出 `--expect-report-sha256` 和独立取得的原财务报告指纹。若使用了约定账本和账期，补上同一对参数。可用上面的 `$identity` 代替 `'--turn', '2'`。核验器会重读整批业务原件，重跑财务插件，并重建归属结果和各层页面。

在上面的工单练习中，先在原目录试一次单组复算。换机后把 `$check` 里的会话和工单路径改为实际接收位置，报告目录与两项指纹换成接收方独立确认的值。

```powershell
$reportPin = $direct.statements[0].report_sha256
& $py -E -S -B -X utf8 -m demo.refund_origin verify @check --folder $direct.folder --expect-link-sha256 $direct.link_sha256 --expect-report-sha256 $reportPin
```

- 退出 **2** 时先看状态。`REFERENCE_REQUIRED` 需要先问清目标。`REVIEW_REQUIRED` 表示核验完成且需要人工核对。对照组的 `original_hold=true`，两组 `ledger_review=false`。只有第二组出现 `OTHER_TURN`，`belongs_to_turn` 为 1。只接收第二组时也应指向第 1 笔。
- 退出 **0** 时，`LOCATED` 只确认目标，`TERMS_ONLY` 只提供登记条件，`CHECKED` 表示登记范围内未发现待查项。没有一种状态批准业务写入。
- 退出 **3** 表示无法确认材料或运行有误。先检查序号、指纹、账期和目录。缺会话原件请向会话保管人索取。SDK 报错时保留现场，不会自动改用另一种运行方式。
