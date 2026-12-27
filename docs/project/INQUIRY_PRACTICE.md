# 只查到一张同额回执，能确认退款吗

订单要退 15 元。调用超时，账面恰好多了 15 元，回执上的订单号也一样。先看回执上的**请求号**。如果钱和订单都对，却属于另一笔请求，这张回执就不能回答刚才的退款有没有记账。

这组练习用于比较固定条件。如果已有一笔合成退款，需要先找人补齐原件，再决定是否查账，用[接手问答](REFUND_CONSULT.md)。

## 自己选下一步

在可信仓库根目录用 CPython 3.11 或 3.12 执行。没有第三方依赖，不需要密钥。英文界面加 `--en`。

```sh
python -E -S -B -X utf8 -m demo.compare_inquiries practice
```

打开终端给出的文件地址，默认是情形 07。按 Tab 选工具，按回车查询。键盘选择建议用方向键。查到新证据后要重新选建议。每种工具最多查一次，提交后可下载记录。切换情形或重来会清空上一次选择。

1. 先查**交易状态**和**回执列表**。已提交，账面从 0.39 元变成 15.39 元。回执上的 `S-04A253CE` 属于另一笔，本次请求是 `R-BE3E58CF`。此时选「已记账」，看清为什么核验后还得转人工。
2. 点**重来**，这次再查**登记原件**。比较下表三种情形。它们对同一请求作不同假设，共用前两次读回，不能合计成三笔退款。
3. 换成情形 03 和 12，检查配置是否保存过。03 有证据支持当时保存成功，后来版本又有更新。12 的当前版本还没达到要保存的版本。把“曾经保存”和“现在仍在用”分开回答。

| 情形 | 原件能说明什么 | 能给出的结论 |
| --- | --- | --- |
| 07 | 文件指纹符合登记，里面的请求、订单和金额一致 | 可确认账本已记账。资金是否到账仍要问支付方。 |
| 09 | 拿到的文件与登记指纹不同 | 保留错件，找回登记原件，保持停手。 |
| 15 | 登记过，但暂时拿不到 | 继续索取原件。缺件不能证明已回滚。 |

页面是含答案的自测文件。材料来自[同题对照原始记录](../../integrations/openjiuwen/inquiry/indexed.json)。每个按钮只揭示本次所选的一种记录，答后才显示用全部材料得到的解释。想实际执行一次合成业务、遇到超时并接手原会话，走[退款首用](REFUND_CASE.md)或[配置保存](CONFIG_SAVE_CASE.md)。

## 换人复算

点**下载调查记录**，另存「怎样在别处复核」里的完整 SHA-256。它是原文件的内容指纹。文件名只带指纹的前 12 位。把原文件放进另一份同版本可信仓库的 `.local` 目录，用页面给出的整条 `recheck` 命令。浏览器若在同名文件后加了序号，只替换命令中的路径。

看到 `ROUTE_VERIFIED`，说明复核人能从锁定的原材料重算每步查到的内容、提议、处置和未查项。比如建议重发，记录依然能复核，处置是 `hold`，写入权限为假。不能用通过复核来证明判断正确、证明是谁操作，或证明操作者没有提前看答案。

`score.raw_correct` 只比较提议与参考处置。`missed` 列出本题要求但没做的读取。`assessment.unchecked` 列出核验器在同意确认或回滚前仍要看的材料。比如状态读回失败，一次查询就足以正确地停手，未查回执仍阻止放行。`assessment.decision` 是核验后处置。建议重发只会留下记录。

## 用 openJiuwen 跑同一组

按[运行手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)准备已核对的 Windows 环境。`$py` 是手册中选定的普通 CPython。只向这里的参数传本仓库受控环境的完整路径。

```powershell
$sdkPy = (Resolve-Path -LiteralPath '.local/rpf-128-129/sdk/Scripts/python.exe').Path
& $py -E -S -B -X utf8 -m demo.compare_inquiries practice --sdk-python $sdkPy
```

成功后打印网页地址和 `script.json` 的独立指纹。将文件放到接收方 `.local` 目录，用 `recheck` 加上文件路径和保存的完整指纹。`SCRIPT_REPLAY_VERIFIED` 表示该组 22 条路线可按固定回复重建。复核过程不启动 SDK。执行当时的框架活动需结合本机隔离日志另查。

此选项实际运行 openJiuwen 0.1.21 的 ReActAgent。固定回复按已查内容选择下一次工具，宿主核对每次输入和执行结果。默认页面只重算固定回复。两组 DeepSeek 数据始终是历史记录。[查看分组结果与限制](STAGE_CLOSEOUT.md#下一次只读查询有什么价值)。

## 只交给其他程序当时能看的信息

[单文件 Node.js 示例](../../community/openjiuwen/examples/inquiry_turn.mjs)只读一份公开问题，返回一个动作。宿主留着 `private.json` 和独立保存的指纹，只传 `prompt.json` 及其指纹。别把页面、题号、源文件、原工单或上一步的私有文件传给参与者。

下面用 PowerShell 7、[已选好的 Python](../项目源文件/RUNBOOK.md#环境) 和可信 Node.js 22 或 24 演练情形 07。在仓库根目录运行，换一个 `--trial` 编号可以试其他题。示例里同一个操作者手动划分两个目录，不提供操作系统级的隔离。

```powershell
$node = (Get-Command node -CommandType Application | Select-Object -First 1).Source
$work = Join-Path (Get-Location) ('.local/inquiry-' + [guid]::NewGuid().ToString('N'))
$client = Join-Path $work 'client'
New-Item -ItemType Directory -Path $client -ErrorAction Stop | Out-Null
Copy-Item -LiteralPath 'community/openjiuwen/examples/inquiry_turn.mjs' -Destination $client -ErrorAction Stop
$rp = @('-E','-S','-B','-X','utf8','-m','demo.compare_inquiries')
$step = & $py @rp turn --trial 7 --out (Join-Path $work 'step-0') | ConvertFrom-Json
if ($LASTEXITCODE) { throw '无法开始调查' }
foreach ($i in 1..4) {
    $public = Join-Path $client "prompt-$i.json"
    $reply = Join-Path $client "reply-$i.json"
    Copy-Item -LiteralPath (Join-Path $step.folder 'prompt.json') -Destination $public -ErrorAction Stop
    $answer = & $node (Join-Path $client 'inquiry_turn.mjs') $public $step.files.'prompt.json' $reply | ConvertFrom-Json
    if ($LASTEXITCODE) { throw "第 $i 步没有合法答复" }
    $answer.action
    $step = & $py @rp turn --resume $step.folder $step.files.'private.json' --reply $reply $answer.reply_sha256 --out (Join-Path $work "step-$i") | ConvertFrom-Json
    if ($LASTEXITCODE) { throw "第 $i 步未通过，保留原文件检查" }
    if ($step.status -eq 'PROPOSAL_RECORDED') { break }
}
if ($step.status -ne 'PROPOSAL_RECORDED') { throw '没有取得建议' }
& $py @rp recheck (Join-Path $step.folder 'route.json') $step.files.'route.json'
```

第 07 题的输出顺序是 `state`、`receipts`、`original`、`confirmed`，最后返回 `ROUTE_VERIFIED`。同样的顺序与建议在浏览器和外部示例中会得到逐字节相同的记录。

### 换成自己的策略

- 示例中的 `choose(view)` 只看 `request` 和 `observations`。金额以分计，配置数值为版本号。`actions` 给出本轮仍允许的读取和四种建议。`session` 是随机区分的场次标识，`turn` 从 1 开始。第一次 `previous_reply_sha256` 为空，之后绑定上一份答复规范化后的字节。
- 每份答复是 UTF-8 JSON 对象，最多 4,096 字节。只给 `request_id`、`prompt_sha256` 和 `action` 三个字段。前两项取自本次请求号和**本轮公开文件原始字节**的完整指纹。最后一项只从 `actions` 选一个。不要回传工具结果或自带判断分数。答复可以有缩进，交给 `--reply` 的指纹仍按收到的原始字节计算。
- 宿主每轮在 `.local` 下指定一个新目录，先从锁定档案和旧选择重建公开问题，再核对答复。文件或输入不符时退出 3，不会查询下一步。核对当前轮文件和各自独立保留的指纹，避免混用旧轮或另一题。参数语法错误退出 2。
- 这是逐步交接示例。保管人可以从早先的目录另走一条路线。最终记录保存选择与证据，不证明唯一作答、盲测资格、签发人或外部平台采用情况。不要把未核验的外部代码放到宿主环境运行。
