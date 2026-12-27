# 一笔退款，原件还缺哪一份

**来件可以同名，不用先给它们改名。** 先向发起人确认查的是哪笔。再把收到的工单和事件文件交给 RunProof。原工单 `ticket.json` 保存的是当时的判断，`events.jsonl` 保存的是那次操作的事件顺序。工单的指纹和事件文件的指纹不同，即使它们来自同一笔退款。

**English.** Use the [three-turn synthetic session](REFUND_ORIGIN.md#跑一次对照) and the commands below. Keep the initiator’s registration separate from the supplied files. The first check needs the event log. After receipt, open `$pair.html` and switch to **English**. Both originals are present but the decision-time hold still applies. Use ordinary Python to verify both rounds.

已经跑过三格或六格超时对照，可[直接接手某一格](REFUND_CASE.md#接手原场)。下文的多附件分次收件使用独立的连续会话，需保留完整原件和每次的交件顺序。

## 先交一份，再补一份

用带 SQLite 的 CPython 3.11 或 3.12、PowerShell 7 和可信源码。已有[三笔会话](REFUND_ORIGIN.md#跑一次对照)时保留 `$session`、`$saved.manifest_sha256` 和 `$py`，无需再跑退款。实跑 openJiuwen 时使用[核对过的 `$sdkPy`](../项目源文件/RUNBOOK.md#准备-openjiuwen)。下例在同一台电脑上模拟发起人、运行保管人和接收人。

1. 发起人从第 2 笔的原会话单独保留事件指纹，交来一份原工单。数字 2 只用于准备练习材料。接收人查单时不指定序号。

```powershell
$work = Join-Path '.local' ('collection-' + [guid]::NewGuid().ToString('N'))
$issued = & $py -E -S -B -X utf8 -m demo.investigate refund --session $session $saved.manifest_sha256 --turn 2 --out "$work/issuer" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $issued.origin.turn -ne 2) { throw '请使用 A、C、B 三笔会话' }
$registration = 'events:' + $issued.origin.events_sha256
$firstFile = "$work/issuer/ticket.json"
```

2. 接收人用独立登记和工单查件。此时工单已到，应向运行保管人要事件文件，无需再问发起人要工单。

```powershell
$q = @('-E', '-S', '-B', '-X', 'utf8', '-m', 'demo.refund_question')
$scope = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256)
$initial = @('--note', '请帮我查昨天那一笔 25 元。', '--original', $registration, '--item', $firstFile)
$first = & $py @q collect @scope @initial --out "$work/first" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $first.next -ne 'events') { throw '未识别原工单或登记不符' }
$first | Select-Object html, matched, missing, collection_sha256
```

3. 运行保管人补交 `events.jsonl`。`--prior` 指定首批记录目录和另存的指纹。保持 `$initial` 的原话、登记顺序和首批文件顺序不变。首批先重算，随后才核对新到文件。只用普通 Python 时删掉 `--sdk-python $sdkPy` 即可。

```powershell
$eventFile = Join-Path $session 'turns/02/events.jsonl'
$reply = @('--prior', $first.folder, $first.collection_sha256, '--add', $eventFile)
$pair = & $py @q collect @scope @initial @reply --sdk-python $sdkPy --out "$work/second" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$pair.complete -or $pair.selected.decision -ne 'hold') { throw '预期收齐，仍须转人工' }
$pair | Select-Object html, complete, review, sdk_tools, sdk_inquiry, collection_sha256
```

直接打开 `$pair.html` 指向的文件。**原件已齐，仍须转人工。** 第 2 笔当时无法读回。事后收齐原件不代表可以再退。展开「复核依据」能看到首批指纹和检查顺序。输出目录中只复制实际收到且核对相符的原始字节。工单仍可用于[查整份财务交接](REFUND_TRACE.md#接收整份合并记录)，工单指纹请向发起人独立取得。

## 把事件文件换成第 1 笔的

保留第一次收到的工单和登记，只换补交文件。两笔都退 25 元，程序应指出第 2 份属于另一笔。文件名相同不影响结论。

```powershell
$wrong = @('--prior', $first.folder, $first.collection_sha256, '--add', (Join-Path $session 'turns/01/events.jsonl'))
$mixed = & $py @q collect @scope @initial @wrong --out "$work/mixed" | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $mixed.complete -or $mixed.excluded[0] -ne 2 -or $mixed.next -ne 'events') { throw '应保留错件和缺件' }
```

| 来件情况 | 接下来怎么做 |
| --- | --- |
| 只有附件，没有独立登记 | 首轮省略 `--original`，附件暂不比对。新目录中沿用首批参数，加 `--prior 目录 指纹 --reply-original 登记`。登记可用请求代号、`ticket:指纹` 或 `events:指纹`。 |
| 有两条矛盾的登记，或把事件指纹写进工单栏 | 先看 `registration_issues` 的行号。向发起人核对类别和批次，不能自动换标签或丢弃其中一项。核实后另起记录，保留旧件。 |
| 多份文件同名或重复 | 每份用一个 `--item`，补交用 `--add`。两批合计最多 12 份，每份最多 256 KiB。相同原件只计一次，错件或不明件仍需另查。 |
| 要从上一班继续 | 原 `collect` 保留一次答复。仍有缺件时，[从首批或两批的原记录继续交接](REFUND_RELAY.md#接连续会话的收件记录)。保留原会话、原话、登记、每次的来件与收件指纹。 |

## 换人复核

接收人要有原会话、两批记录目录、原话、登记和实际来件。分别从可信渠道取得会话清单、首批和补交记录的指纹。用同版源码和普通 Python 重建 `$scope`、`$initial` 和 `$reply`，可以换目录。下面沿用同机练习值。

```powershell
$seen = & $py @q check-collection @scope @initial @reply --folder $pair.folder --expect-collection-sha256 $pair.collection_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or !$seen.recomputed -or !$seen.complete -or !$seen.review) { throw '原件交接复算失败' }
```

退出 2 表示核对结束，仍有待办。退出 0 表示所查材料与判断相符。退出 3 表示输入、验证或执行失败。文件指纹只能校验内容，不证明签发人或实际送达时间。任何结果都不授权写入。

## 在网页里分次选文件

按[合成会话导出](REFUND_QUESTION.md#换成已保存的合成会话)生成私有目录。在本机工作台打开「只收到交班话」和「核对自己的合成会话」。导入目录和指纹，填写交班话与独立的 `$registration`，点击「按发起记录查单」。

展开「从混放的附件里找这笔原件」。先选 `$firstFile` 和第 1 笔事件文件，再选 `$eventFile`。会看到原件收齐和另有 1 份不符。用「保存收到的」可取出核对过的字节。上方的「下载原工单」由本机核验器从目录重建，不证明对方交过这份文件。

附件只在浏览器里比对，不随目录送给本机服务。这里只区分相符、重复和不符。要区分别笔与未知文件，或保存两轮可交接的记录，用终端。换单、修改原话或清空附件都会清掉网页中的这次选择。

## 同一份答复预算

在同一场三笔会话上重跑[固定的 16 种情况](../../ci/refund_collection_study.py)，每笔每题最多补问一次。结果与限制见[阶段报告](STAGE_CLOSEOUT.md#一次补问能收齐多少份原件)。

```powershell
$study = & $py -E -S -B -X utf8 -m ci.refund_collection_study @scope --out "$work/study" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $study.trials -ne 48) { throw '合成对照未完成' }
$study.totals
& $py -E -S -B -X utf8 -m ci.refund_collection_study @scope --check "$work/study/study.json" $study.study_sha256
if ($LASTEXITCODE -ne 0) { throw '对照复核失败' }
```

在创建结果的命令里可增加 `--sdk-python $sdkPy` 并换用新输出目录。若原会话的三种结果各有至少两笔同额样本，可在创建与复核两条命令都加 `--last`，改用每种结果的最后一笔。对照只检验预先约定的收件问题，没有模拟真人理解能力。
