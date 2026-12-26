# 把财务表里的回执查回原退款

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

以上命令核对 `compare` 的两组模拟输入。核对 `receive` 的单组交接时，还必须给出 `--expect-report-sha256` 和独立取得的原财务报告指纹。若使用了约定账本和账期，补上同一对参数。核验器会重读整批业务原件，重跑财务插件，并重建归属结果和各层页面。

- 退出 **2** 表示核验完成且需要人工核对。示例应有 `original_hold=true`，两组 `ledger_review=false`。只有第二组出现 `OTHER_TURN`，`belongs_to_turn` 为 1。保留原件，向财务核实标出的行。
- 退出 **0** 时，`CHECKED` 表示登记范围内未发现待查项。`TERMS_ONLY` 只提供登记条件。两者均不批准业务写入。
- 退出 **3** 表示无法确认材料或运行有误。先检查序号、指纹、账期和目录。缺会话原件请向会话保管人索取。SDK 报错时保留现场，不会自动改用另一种运行方式。
