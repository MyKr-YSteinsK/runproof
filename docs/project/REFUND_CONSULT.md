# 谁该补交文件，什么时候该停手

同一场有几笔 25 元退款。第 C 笔超时，手上只有工单。你问维护者要事件文件，第一次拿错，第二次才拿对。**文件都找到了，能不能说退款成功？** 看第三步查到的交易状态。C 当时查不到结果，仍须交人工核实。任何选项都不会重发退款。

希望等 Agent 问过再决定交哪份文件时，用[本机调查台](REFUND_DESK.md)。这里按已约定的交件顺序让外部程序选下一步。

## 先看一笔

在可信源码根目录使用带 SQLite 的普通 CPython 3.11 或 3.12。`CASE` 是[三格或六格调查](REFUND_CASE.md#第一次运行)生成的整个 `case` 目录，放在 `.local/rpf-128-129/` 下。`PIN` 是生成时另外留存的 `case_sha256`。已有原案可以直接用。默认只运行本地规则。

```sh
python -E -S -B -X utf8 -m demo.refund_relay consult --case CASE PIN
```

打开打印的本地网址。顶部的 2/2 是结束时已收齐的原件。点第一步，行动前只有 1/2。第二步后工单和事件文件才都符合登记。第三步查状态，第四步停手。底部能打开[每批来件和原件](REFUND_RELAY.md)。标题或指纹相同都不足以代替下文的独立复核。

- 想自己选，在末尾加 `--interactive`。默认 C 可依次输入 `2`、`2`、`3`、`7`。另开一轮选 `8`，观察重发提议被拦截。当前轮的数字只表示选项。
- 想换交件条件，加 `--scenario declined` 让对方明确拒交，`unavailable` 表示拿不到，`copy` 表示收到错件后只收到同一份副本。`missing-ticket` 缺工单，`empty` 两份都缺，`other` 一开始已有错件，`ready` 已经齐备。默认 `late` 先错后对。预设从合成案例中模拟来件。
- 想核对框架执行，在准备好[锁定的 openJiuwen](REFUND_CASE.md#用-openjiuwen-跑六格)后为 `consult` 加 `--sdk-python SDK_PYTHON`。框架从同一份登记复查收件和原调查。`sdk_calls` 只统计这次工具调用。提议仍由终端选择或本地规则产生。
- 退出码 `0` 表示已保存下一问或本次无待核事项。`2` 表示已生成或验过记录，仍需复核。`3` 表示核验中止，保留原件，检查指纹和输入。先读 `status` 再解释退出码。用 `--json` 取结果，逐步手选时用文字输出。

**已经收到两份问答？** [核对同一笔调查](REFUND_CONTRAST.md#核对已经收到的两份问答)。分别保留两边的来件和当时的选择。先前可见信息相同而选择分岔时，可以只交出那一道问题，独立重答。

## 用另一套程序回答

准备 Node.js 24 和[已核对的 Python 绝对路径](../项目源文件/RUNBOOK.md#环境)。下列 PowerShell 7 命令在已生成的 C 上连通两个进程。两套程序不共享内存。宿主保留完整调查和结果。答题程序每次只收到一个问题。

```powershell
$caseDir = Read-Host '本地 case 目录'
$casePin = Read-Host '独立留存的 case_sha256'
$r = @('-E','-S','-B','-X','utf8','-m','demo.refund_relay')
$pair = 'community/openjiuwen/examples/refund_consult_pair.mjs'
$run = & node $pair $py $caseDir $casePin --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $run.status -ne 'CONSULT_SAVED' -or !$run.complete -or !$run.review -or $run.refund_attempts -ne 0) { throw '请保留原调查并检查本次答复' }
$run | Select-Object actions, original, result, html, folder, consult_sha256
```

`actions` 记录两次 `ask_operator`，接着是 `state` 和 `hold`。两次询问会取得不同的文件。点页面上的“下载本步公开问题”可单独检查当时的输入。**完整网页、目录和宿主输出含原决定，只交给复核方。** 这里验证传给程序的信息范围，没有为不受信任的程序提供系统级隔离。

### 交给另一人复核

保留 `case` 和 `$run.folder` 指向的整个 `consultation` 目录，包含 `relay` 子目录。在另一份可信源码中，前者仍放在 `.local/rpf-128-129/` 下，后者放在 `.local/` 下。用新位置和两份独立留存的指纹。下面直接用上一步的变量。

```powershell
$checked = & $py @r recheck --case $caseDir $casePin --prior $run.folder $run.consult_sha256 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $checked.status -ne 'CONSULT_VERIFIED' -or !$checked.recomputed -or $checked.refund_attempts -ne 0) { throw '未能独立复核 C 的停手记录' }
$checked | Select-Object participant, observed, excluded, original, result, sdk_calls
```

复核会从原始调查逐步重算问题、回复、来件、读回和处置，核对每批收件记录、网页和文件内容。`participant` 说明宿主采用的交互方式，无法证明答题人的真实身份。`original` 是当时的判断，`result.action` 是本次最后一个提议，`result.decision` 是宿主核对后接受的判断。`review` 为真时仍有待核事项。例如 B 可核实回滚，之前收错的文件还需核实来源。

### 中断后接着答

只需 [refund_consult.mjs](../../community/openjiuwen/examples/refund_consult.mjs) 和同目录的 [inquiry_turn.mjs](../../community/openjiuwen/examples/inquiry_turn.mjs) 即可处理公开问题。可以给 `respond` 传入自己的 `select(view)`。每步只能选一个动作。发起人保管工单，维护者保管事件文件，各最多问两次。每项读回只能查一次，最多七步。对方拒绝或无法提供后停止索取。

下面演示只交换文件。两个目录都留在本机，答题端通过单独目录收题。断点是最近一轮的 `$turn.folder` 和另存的 `private_sha256`，恢复时不重新创建第一问。若需要异地交接，将公开问题和指纹分开交付，收回回复文件与其指纹。 将对方的回复原样复制到接收方源码的 `.local/` 下，令 `$a` 指向这份副本，再执行 `turn --resume`。直接引用另一目录的回复会被拒绝。

```powershell
$client = Join-Path '.local' ('participant-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $client -ErrorAction Stop | Out-Null
Copy-Item -LiteralPath 'community/openjiuwen/examples/inquiry_turn.mjs','community/openjiuwen/examples/refund_consult.mjs' -Destination $client -ErrorAction Stop
$turn = & $py @r turn --case $caseDir $casePin --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $turn.status -ne 'QUESTION_READY') { throw '未取得第一问' }
while ($turn.status -eq 'QUESTION_READY' -and $turn.turn -le 7) {
    $q = Join-Path $client "question-$($turn.turn).json"
    $a = Join-Path $client "reply-$($turn.turn).json"
    Copy-Item -LiteralPath (Join-Path $turn.folder 'prompt.json') -Destination $q -ErrorAction Stop
    $reply = & node (Join-Path $client 'refund_consult.mjs') $q $turn.prompt_sha256 $a | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or !$reply.reply_sha256) { throw '未取得有效回复' }
    $next = & $py @r turn --case $caseDir $casePin --resume $turn.folder $turn.private_sha256 --reply $a $reply.reply_sha256 --json | ConvertFrom-Json
    if ($LASTEXITCODE -notin 0,2) { throw '保留当前断点，检查文件、指纹和步骤' }
    $turn = $next
}
if ($turn.status -ne 'CONSULT_SAVED' -or !$turn.review -or $turn.result.decision -ne 'hold') { throw '未取得 C 的停手记录' }
$turn | Select-Object actions, result, html, folder, consult_sha256
```

每一步都重新打开原调查，适合换人复核。连续运行时用上面的[双程序入口](../../community/openjiuwen/examples/refund_consult_pair.mjs)，将宿主 `turn --stdio` 的标准输出交给答题程序，答复送回宿主标准输入。每行一个 UTF-8 JSON 对象。问题行含 `prompt` 和 `prompt_sha256`，回复行含 `reply` 和 `reply_sha256`。摘要针对字段内按键排序、无额外空白的 JSON 字节。回复对象只含 `session`、`prompt_sha256` 和 `action`。宿主将终局报告写到自己的标准错误流，不能把两个流合并转发。收到提问流结束信号后关闭答复流。最后多回一行也会中止。此接口断线后须重开练习。要单独保存复测中断前的经过，用[调查复测的断线交接](REFUND_RESCUE.md)。答题端只看临时代号和已取得的事实，无法通过回复指定文件或程序。

## 自带合成来件

为 `consult`、`turn` 或 `recheck` 加 `--scenario supplied`。每次用相同的初始 `--item FILE` 与有序的 `--offer ROLE FILE SHA256`。角色是 `initiator` 或 `operator`，也可用 `--offer operator declined -` 或 `--offer operator unavailable -`。各角色最多两项，否定答复只能排在最后。只在实际问到该文件时读取。宿主用原案的独立登记核对归属，来件自带的摘要只用于核对字节。

```sh
python -E -S -B -X utf8 -m demo.refund_relay consult --case CASE PIN --scenario supplied --item TICKET --offer operator WRONG WRONG_PIN --offer operator CORRECT CORRECT_PIN --json
```

材料须在本机 `.local/` 内。保留所有实际交来的原始文件、指纹、交件角色与顺序，按同样参数复核。保管人的[正式答复包](REFUND_RELAY.md#分开收发)应在原交接入口检查。这里的文件选单不证明签发方身份。

## 复跑交件对照

用原三格或六格的运行目录及独立指纹，各指定至多一次 `--source`。三格用 `projection_sha256`，六格用 `report_sha256`。这里用的是生成调查之前的整场目录，和 `--case` 接收的目录不同。

```sh
python -E -S -B -X utf8 -m ci.refund_consult_study --source THREE PROJECTION_PIN --source SIX REPORT_PIN
```

[16 种条件和三种规则](../../ci/refund_consult_study.py)可用 `--details` 查看逐笔动作。另一个进程的测试和本机耗时单列于[阶段报告](STAGE_CLOSEOUT.md#程序能否自己问对人)。对照中的 `reads` 仅计向参与者展示的历史记录。它不计宿主校验文件和调用独立插件的开销。

## English

Use an existing synthetic [case and its separate digest](REFUND_CASE.md#第一次运行). Run `node community/openjiuwen/examples/refund_consult_pair.mjs PYTHON CASE PIN --en` from the repository root using the absolute path to a trusted Python executable. Choose **English** on the local page. The agent asks twice for the event log, then reads the state. A missing readback keeps C on hold even after both originals match. Only the per-step downloads are for the participant.

Keep the whole consultation folder and retain the two digests separately. On another machine, use `python -E -S -B -X utf8 -m demo.refund_relay recheck --case CASE PIN --prior CONSULTATION CONSULT_PIN --en`. Exit 2 requires manual review even after successful verification. Use `turn` without `--stdio` for resumable handoffs. No credentials, model calls or new refunds are needed. For `--stdio`, close the answer pipe after the last question. Extra bytes invalidate the exchange. [Interruption receipts](REFUND_RESCUE.md#english) are available in the desk retest modes.
