# 两份退款调查，差别出在哪一步

一笔 25 元退款超时。两边问同一位维护者，第一次都收到另一笔的文件。**甲停手。乙再问一次，拿到对应原件。** 这次多问能否改变判断，要看当时还查到了什么。

想检查改版有没有破坏以前都能答对的题，直接用原调查[复测整场](REFUND_TRIAL.md)。同一动作在不同交件条件下的后果可以分开看。

## 先试两种做法

用已有[合成退款调查](REFUND_CASE.md#第一次运行)。在可信源码根目录运行下面这条命令。把 `CASE` 换成原来生成的整个 `case` 目录，把 `PIN` 换成当时单独保存的 64 位 `case_sha256`。只需带 SQLite 的 CPython 3.11 或 3.12。无需密钥。

```sh
python -E -S -B -X utf8 -m demo.refund_relay contrast --case CASE PIN --example
```

打开终端给出的本地地址。两边使用相同的交件条件。甲固定只向每人问一轮，乙根据已收到的材料选择下一步。两边都由离线规则作答。第 2 步是首次分歧。看右边取得原件后的状态，再看原决定。

| 原案 | 甲只问一轮 | 乙再问一次 | 仍要处理 |
| --- | --- | --- | --- |
| A | 缺事件文件，停手 | 两份原件都对，查到已提交和一条匹配回执，确认记账 | 查清错件来自哪里。记账不能证明收款人已收到钱 |
| B | 缺事件文件，停手 | 查到已回滚，回执列表为空 | 留存错件，不能自动重发退款 |
| C，默认 | 缺事件文件，停手 | 原件已齐，当时仍然查不到状态，停手 | 核对实际到账。后来的回执不能改写当时的判断 |

想换格，[沿用同一场运行](REFUND_CASE.md#接手原场)选择 `A-follow` 或 `B-follow`，再用新调查及其指纹执行上面的命令。不同格是不同请求。对照只接收同一份原调查下的两次问答。

看到 `CONTRAST_SAVED` 或 `CONTRAST_VERIFIED` 后再看退出码。`0` 表示两份记录都没有留下待核事项，`2` 表示至少一份需要人工处理。示例三格均为 `2`，因为收到过错件。`3` 表示核验中止。保留原件，检查原案、两份问答和各自的指纹。任何退出码都不授权再次退款。

## 只交出分歧那一问

先前看到的事实与问答顺序都相同，行动选择却不同时，才会出现“下载问题”。把这份 `prompt.json` 和单独保存的问题指纹交给新的答题程序，**不要交整个页面或目录**。页面有双方选择、原案和结论。新问题另起一套编号，不接受原问答中的旧回复。

以下 PowerShell 7 示例从生成对照开始。在[核对 Python 路径](../项目源文件/RUNBOOK.md#环境)后使用 `$py`，另需 Node.js 24。输入原案目录时不加外层引号。

```powershell
$caseDir = Read-Host '原案 case 目录'
$casePin = Read-Host '单独保留的 case_sha256'
$r = @('-E','-S','-B','-X','utf8','-m','demo.refund_relay','contrast','--case',$caseDir,$casePin)
$pair = & $py @r --example --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $pair.status -ne 'CONTRAST_SAVED' -or $pair.comparison.first.step -ne 2 -or !$pair.prompt_sha256) { throw '请检查原调查和本次对照' }
Write-Output ([uri]::new($pair.html).AbsoluteUri)
Write-Output ("对照目录  " + $pair.folder)
Write-Output ("对照指纹  " + $pair.contrast_sha256)
Write-Output ("问题指纹  " + $pair.prompt_sha256)
```

下例把新问题复制到另一个目录，让[外部程序](../../community/openjiuwen/examples/refund_consult.mjs)读取这一份问题。实际换机时，答题端取得问题和问题指纹后，只需上述程序和同目录的 [inquiry_turn.mjs](../../community/openjiuwen/examples/inquiry_turn.mjs)。答题端保留 `reply_sha256`。复核方将答复放进自己源码根下的 `.local/` 新目录，不能直接指向另一套程序或浏览器的下载目录。

```powershell
$reader = New-Item -ItemType Directory -Path (Join-Path '.local' ('reanswer-' + [guid]::NewGuid().ToString('N')))
$question = Join-Path $reader.FullName 'prompt.json'
$reply = Join-Path $reader.FullName 'reply.json'
Copy-Item -LiteralPath (Join-Path $pair.folder 'prompt.json') -Destination $question
$answer = & node community/openjiuwen/examples/refund_consult.mjs $question $pair.prompt_sha256 $reply | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$answer.reply_sha256) { throw '答题端未返回完整回复' }
$check = & $py @r --example --check $pair.folder $pair.contrast_sha256 --answer $reply $answer.reply_sha256 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $check.status -ne 'CONTRAST_VERIFIED' -or !$check.recomputed -or $check.answer.executed -ne $false) { throw '请检查对照、问题和新回复' }
$check.answer | Format-List action, matches, reason, executed
```

示例应返回 `ask_operator`，与 `right`（乙）相同，`executed` 为 `false`。宿主只核对选择，没有再去问人，也没有重发退款。程序可换成自己的判断规则。第三个回答不构成多数表决。若只想复核记录，可省略 `--answer` 及其两个参数。

## 核对已经收到的两份问答

收到的两份[接手记录](REFUND_CONSULT.md#交给另一人复核)要各自带完整目录和独立留存的 `consult_sha256`。下面继续使用刚才的示例，分别取出两边的原始问答。替换成实际交件时，填入接收方持有的目录、指纹及每边的交件条件。

```powershell
$left = Join-Path $pair.folder 'left'
$right = Join-Path $pair.folder 'right'
$both = @('--left',$left,$pair.comparison.left.consult_sha256,'--right',$right,$pair.comparison.right.consult_sha256)
$review = & $py @r @both --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $review.status -ne 'CONTRAST_SAVED') { throw '未能核对示例中的两次问答' }
$verified = & $py @r @both --check $review.folder $review.contrast_sha256 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $verified.status -ne 'CONTRAST_VERIFIED' -or $verified.refund_attempts -ne 0) { throw '请保留原件检查来源' }
$verified.comparison | Select-Object first, same, original, review | ConvertTo-Json -Depth 4
```

- 除默认的 `late` 外，按各自原条件加 `--left-scenario`、`--right-scenario`。例如一边 `declined`，另一边 `unavailable`。两边都问过且都停手，第一位保管人明确拒交，第二位本次无法提供。首次差别来自答复，不能当成程序在同一问题上选错。
- 自带合成材料的一侧用 `--left-scenario supplied` 或 `--right-scenario supplied`。按[原始交件顺序](REFUND_CONSULT.md#自带合成来件)给每个 `--item`、`--offer` 加上对应的 `left-` 或 `right-` 前缀，如 `--left-item FILE` 和 `--right-offer operator FILE SHA256`。只读实际索取的答复文件。不把未问到的候选当成已收到的材料。
- 同一份副本只算一份。即使两边各自用了不同的临时编号，也不能据此认定有两位独立调查者。两个内容不同的错件在答题端可能都只显示成“第一份陌生文件”。复核端另查实际来件，不把这种情况说成答题程序当时分辨出了两个文件。
- 换目录时，可信源码下的 `.local/rpf-128-129/` 保存原案，`.local/` 保存对照和各自的问答目录。示例把两份问答一起保存在结果目录，复核用 `--example --check DIR SHA256`。手动选取的两份问答需同时给出原来的左右位置与材料，再加 `--check DIR SHA256`。另存指纹。不能靠页面自报的数字证明来源。

## 复跑两组对照

在已准备的三格和六格[原场](REFUND_CASE.md#接手原场)上运行，分别给出运行目录和生成时的独立指纹，不能传单格目录。也可只提供一个 `--source`。需要已核对的 Node.js 24 绝对路径。整组复算要逐次调用独立工具，耗时比检查一笔长。

```sh
python -E -S -B -X utf8 -m ci.refund_contrast_study --node NODE_PATH --source THREE_DIR THREE_SHA256 --source SIX_DIR SIX_SHA256
```

第一组固定交件，比较四种答法。第二组固定外部程序，改变交件。加 `--details` 看逐对结果。[看实测条件与限制](STAGE_CLOSEOUT.md#两份都停手分歧在哪里)。

## English

Run the first command with the complete [synthetic case](REFUND_CASE.md#第一次运行) and the digest retained separately. Add `--en`. Open the local page and select **English**. At step 2 one rule stops and the other asks again. Case C still needs manual review. Exit 2 is expected. A booking does not establish that the recipient got the money.

Only the detached question and its digest belong with a new participant. Keep the page, both original consultations and their digests with the reviewer. Rebuild the example with `contrast --case CASE PIN --example --check FOLDER SHA256`. For saved consultations, replace `--example` with `--left DIR PIN --right DIR PIN` and the original options for each side. To compare a fresh reply without executing it, add `--answer FILE SHA256`. Keep that file under the receiving checkout’s `.local/` directory.
