# 错交一份事件文件后，接着查原来的退款

同一场有几笔 25 元退款。你拿到第 C 格的工单，保管人却先送来了第 A 格的事件文件。**保留这次错件，继续索取 C 的原件。** 收齐后仍要人工核实。当时查不到账，后来找到文件不能授权再退一次。

**English.** Use the `case` directory and separate case digest from [one synthetic run](REFUND_CASE.md#第一次运行). In the first command below, add `--en` for terminal instructions or use `--json` for a receipt. Choose **English** on the page. View batch 2, then batch 3. Only the latter has both originals. The decision-time hold stays in force. Use `verify --practice` with both independently retained digests to check the exercise in another directory.

For a [custodian handoff](#分开收发), choose `other` to retain a wrong delivery or `missing` to start with just the ticket. Use the same option throughout. After the requested file arrives, exit 0 means the outcome was checked, 2 means a person must still review it, and 3 means verification failed. No result permits another refund.

如果希望接手程序自己判断向谁要文件，先[试逐步补问](REFUND_CONSULT.md)。下文从已经开好的请求开始，适合保管人按单交件。

## 从已核对的调查接手

先用可信源码、带 SQLite 的普通 CPython 3.11 或 3.12。已有[三格或六格调查](REFUND_CASE.md)时保留 `case` 整个目录和另存的 `case_sha256`。第一次运行则先按[首次运行](REFUND_CASE.md#第一次运行)生成一次。下面的 `CASE` 是本机页面 `index.html` 的上级目录，`PIN` 是当时打印的 64 位指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_relay practice CASE PIN
```

打开打印的 `file:///.../relay/index.html`。用 Tab 和回车选批次。第 1 批有工单，第 2 批多一份别笔的文件，第 3 批收到按单答复，才可以下载这笔的事件文件。错件保留在原调查中，交接页不提供它的下载。底部可打开最终工单和独立插件的收件记录。页面使用已保存的字节，不会访问业务系统。

`practice` 只用于合成练习。它明确使用原调查中正确的那份文件来模拟保管人的答复。实际需要自己交件时，使用[分开收发](#分开收发)，不会根据正确答案替你填件。

### 在另一个目录复核

以下用 PowerShell 7。`$py` 为[已核对的解释器](../项目源文件/RUNBOOK.md#环境)。运行练习时，命令行和 JSON 模式任选一种。已有 `$study` 时可直接用 `$study.folder` 和留存的 `$study.case_sha256`。

```powershell
$caseDir = Read-Host '本地 case 目录'
$casePin = Read-Host '独立留存的 case_sha256'
$r = @('-E','-S','-B','-X','utf8','-m','demo.refund_relay')
$run = & $py @r practice $caseDir $casePin --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$run.complete -or !$run.review) { throw '请核对原调查和交接目录' }
$run | Select-Object html, folder, matched, excluded, relay_sha256, refund_attempts
```

交接时保留 `case` 目录，放在可信源码的 `.local/rpf-128-129/` 下。把本次输出的 `request`、`reply`、`relay` 三个同级目录一起复制到 `.local` 下的新位置。两个指纹通过独立可信的途径确认。接收方可用普通 Python 重算，不需要 SDK、在线模型或原来的进程。

```powershell
$verified = & $py @r verify --practice --case $caseDir $casePin --prior $run.folder $run.relay_sha256 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$verified.recomputed -or !$verified.complete -or !$verified.review -or $verified.refund_attempts -ne 0) { throw '请保留材料，检查交接是否完整' }
$verified | Select-Object selected, matched, excluded, batches, sdk_calls
```

换机时将路径改为接收方本地路径。`--prior` 指向 `relay`，不可指向 `relay/collection`。`matched` 应为工单第 1 份、事件第 3 份，`excluded` 为第 2 份。在 C 格，`selected.decision` 仍是 `hold`。

## 分开收发

选一笔已核对的合成退款。沿用上面的 `$py`、`$r`、`$caseDir` 和 `$casePin`。有两种起点，`open`、`add` 和 `verify` 必须沿用同一个起点。

| 起点 | 选项 | 拿到原件以后 |
| --- | --- | --- |
| 已经收过一份别笔的文件 | `other`（默认） | 保留第 2 份错件，第 3 份补齐，仍需人工复核。 |
| 只拿到工单 | `missing` | 第 2 份补齐。A 格确认退款，B 格确认已回滚，C 格仍须停手。 |

把下方的 `other` 换成 `missing` 就能从早一批开始。要改查另一笔，请先用 [`reuse`](REFUND_CASE.md) 取得那一笔的目录和指纹。无需再发起退款。

```powershell
$source = @('--case', $caseDir, $casePin, '--from', 'other')
$start = & $py @r open @source --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $start.complete -or $start.issued.Count -ne 1) { throw '先查缺件' }
$order = $start.issued[0]
$req = Join-Path $start.folder "desk/$($order.file)"
$start | Format-List folder, relay_sha256, register_sha256
$order | Format-List to, file, reference
```

**给运行保管人的是这一张请求单。** 在 `$start.html` 的最新批次可直接下载。保管人先独立确认发起登记、对应指纹、角色、可交范围和 `reference`。登记只列工单和事件的指纹及各自保管人。不能拿来件本身反推登记。练习中从本机取这些值来检查操作，不证明现实中的身份或权限。可以在[另一个目录运行同一套保管工具](../../community/openjiuwen/EVIDENCE_REPLY.md)。

下面用已核对的合成原案模拟保管人。先从独立留存的指纹核对原案。查 A-follow 时用 B-follow 做错件，查其他请求时用 A-follow。这样第一份总是另一笔，第二份才是本笔。实际交接中，应由保管人从可信登记取得目标指纹和获准读取的文件清单。

```powershell
$bytes = [IO.File]::ReadAllBytes((Convert-Path -LiteralPath (Join-Path $caseDir 'case.json')))
if ([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)) -ine $casePin) { throw '原案已变' }
$caseData = [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json -AsHashtable
$otherCell = if ($caseData.cell -eq 'A-follow') { 'B-follow' } else { 'A-follow' }
$reg = @('--register', "$($start.folder)/register.json", '--expect-register-sha256', $start.register_sha256)
$permit = @('--owner','operator','--allow-slot','events','--request',$req,'--reference',$order.reference)
$wrong = Join-Path $caseDir "source/run/cells/$otherCell/events.jsonl"
$right = Join-Path $caseDir 'matched/events.jsonl'
$parcel = Join-Path '.local' ('reply-' + [guid]::NewGuid().ToString('N'))
```

**根据读取权限二选一**，生成本机回件后直接去[接收并复算](#接收并复算)。两种方式均不会发送文件。

### 只允许取一份

先看说明，再选一个位置。这里只限制保管工具对候选文件的读取。发起方与接收方仍需核对整份原案。`offer` 不读取候选原件，`pick` 在本次调用中只读所选的一份。清单或顺序改变时需重新核对。

```powershell
$one = 'community/openjiuwen/pick_evidence.py'
$choices = @('--candidate', '同场另一笔', $wrong, '--candidate', '本笔封存记录', $right)
$menu = & $py -I -S -B -X utf8 $one offer @reg @permit @choices | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $menu.reads -ne 0) { throw '先核对请求和清单' }
$menu.question | Format-List slot, candidates
$confirm = @('--expect-offer-sha256', $menu.offer_sha256, '--expect-original-sha256', $caseData.decision.events_sha256)
$sent = & $py -I -S -B -X utf8 $one pick @reg @permit @choices @confirm --position 2 --out $parcel | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $sent.status -ne 'MATCH' -or $sent.reads -ne 1 -or $sent.sent) { throw "停止交件 $($sent.status)" }
```

另开一次合成练习，把 `--position 2` 改成 `--position 1`，应在此处报 `WRONG_FILE`，没有回件目录。改成 `0` 则是 `SKIPPED`，未读任何候选。两种情形均应停在这里，不自动换下一份。要让程序按说明选，见[保管人接入](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)。

### 允许核对全部候选

两份都获准读取时，可以按登记逐份查找。确认仅第 2 份匹配，再用 `--expect-selection-sha256` 核对预览和准备之间没有变化。

```powershell
$replyTool = 'community/openjiuwen/reply_evidence.py'
$files = @('--file',$wrong,'--file',$right)
$pick = & $py -I -S -B -X utf8 $replyTool check @reg @permit @files | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $pick.selected[0].file -ne 2) { throw '先检查授权和候选原件' }
$pick | Format-List selected, excluded, copies
$sent = & $py -I -S -B -X utf8 $replyTool prepare @reg @permit @files --expect-selection-sha256 $pick.selection_sha256 --out $parcel | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $sent.sent) { throw '未取得本机回件' }
```

### 接收并复算

`complete` 只表示工单和事件都已找到。应看 `selected.decision` 确认当时的处置，看 `review` 判断是否需要人工复核。退出 0 可得到已核对的结论，退出 2 仍需人工复核。退出 3 表示输入或复算失败，应保留原件并停止。三种情况都没有授权再次退款。

```powershell
$answer = @('--parcel', $parcel, $sent.reply_sha256)
$last = & $py @r add @source --prior $start.folder $start.relay_sha256 @answer --json | ConvertFrom-Json
$code = $LASTEXITCODE
if ($code -notin 0,2 -or !$last.complete -or $last.review -ne ($code -eq 2) -or $last.refund_attempts -ne 0) {
    throw '请核对请求和回件'
}
$seen = & $py @r verify @source --prior $last.folder $last.relay_sha256 @answer --json | ConvertFrom-Json
if ($LASTEXITCODE -ne $code -or !$seen.recomputed -or !$seen.complete -or $seen.review -ne $last.review -or
    $seen.relay_sha256 -cne $last.relay_sha256 -or $seen.refund_attempts -ne 0) {
    throw '交接复核失败'
}
$seen | Format-List html, batches, matched, excluded, review, refund_attempts
$seen.selected | Format-List turn, decision, after_close
```

`open`、`add`、`practice` 可选用[本项目的锁定版 openJiuwen](../项目源文件/RUNBOOK.md#准备-openjiuwen)，在命令中加 `--sdk-python $sdkPy`。已有批次按原件复算。接到新文件时只调度新这一批。SDK 收件工具只得到两个目标指纹、角色代号和已到或新增的目标指纹。收齐后才开始本笔业务调查。`verify` 只用普通 Python。

## 接连续会话的收件记录

[在连续会话交错事件文件](REFUND_COLLECTION.md#把事件文件换成第-1-笔的)后，沿用原话、独立登记、第 2 笔的工单以及两次收件记录。`$first` 和 `$mixed` 指向原来两批的 `collection` 目录。`--item` 按当时顺序列出实际收到的文件，包括错件。新交来的散件用 `--files`。

```powershell
$r = @('-E','-S','-B','-X','utf8','-m','demo.refund_relay')
$old = @('--session', $session, $saved.manifest_sha256) + $initial + @(
  '--item', (Join-Path $session 'turns/01/events.jsonl'),
  '--collection', $first.folder, $first.collection_sha256,
  '--collection', $mixed.folder, $mixed.collection_sha256)
$shift = & $py @r open @old --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $shift.excluded[0] -ne 2) { throw '先核对最初两批' }
$newFile = Join-Path $session 'turns/02/events.jsonl'
$full = & $py @r add @old --prior $shift.folder $shift.relay_sha256 --files $newFile --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$full.complete -or $full.matched.events -ne 3) { throw '应由第 3 份补齐' }
$check = & $py @r verify @old --prior $full.folder $full.relay_sha256 --files $newFile --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$check.recomputed -or $check.selected.decision -ne 'hold') { throw '仍须保留当时的停手' }
```

## 继续交件的边界

- 只收到首批时传一组 `--collection 目录 指纹`。首批没有登记时，先在原入口补登记。保留补登记前后的两份记录，登记本身不会多算一批文件。
- `add` 要保留原始参数、上一份 `relay` 目录及指纹，按到件顺序重列之前每批 `--files 文件…` 或 `--parcel 目录 指纹`。最后一组才是新增的一批。`verify` 重列全部交件。回件可以对应更早的单，只要指纹、保管人和当前缺口仍相符。原来件必须另外保存。
- 使用 `.local` 下的普通文件。最多 5 批、合计 12 份原件，每份不超过 256 KiB。全是先前副本的一批会被拒绝。已收齐或达到上限就停止接收。若仍有缺口，保留材料交人工核实。
- 退出 0 表示收件核对通过，2 表示已检查仍有待办，3 表示输入或复核失败。看到 `RELAY_CHANGED` 时核对源码版本、页面和文件，`RELAY_MISMATCH` 要查批次、来源与指纹。原来的转人工、未确认到账和发件方身份等问题不会因哈希相同而消失。任何退出码都不授权退款。

## 复跑不同取件方式的对照

```powershell
$comparison = & $py -E -S -B -X utf8 -m ci.refund_relay_study $caseDir $casePin | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $comparison.sent) { throw '请先复核原场' }
$comparison.totals
$comparison.metadata_bytes
```

每次都从只持有工单开始，轮换同名文件的位置，再分别移除正确文件、不给文件。[查看结果和适用范围](STAGE_CLOSEOUT.md#收错原件后接着查)。这条命令不传文件，也不创建新退款。
