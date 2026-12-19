# RunProof EffectWitness

参考 Agent 页面顶部可进入证据工作台。收到交接时选择整个目录并填写另行取得的索引 SHA-256，先清点文件，再复制命令从原件重算。核对补件时还可载入前一批的接手回执，找出仍需要跟进的请求。完整包只连接本机参考 Agent，其他平台视图展示已保存的样本。

## 不写业务库也能试

网页启动后，打开证据工作台的「连续调查」，载入三批交班练习。也可以直接从 `app/` 目录用 PowerShell 核对五笔请求。将 `$py` 设成已核对的 Python 绝对路径。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --assess-loss --summary zh-CN
```

四笔仍需人工处理，预期退出码为 2。试着对照网页查看少了第一批时哪两笔会被漏掉。

## 从退款建议查到原始事件

在参考 Agent 页点「试判六次超时」，再选「连续退款」。只有公开题面时，可以核对一至三份答卷。要按原序号查事件，维护者可在本包的 `app/` 目录运行以下命令。使用带 SQLite 的 CPython 3.12，不需要安装 openJiuwen。

把本批 `manifest.json`、`framework/audit.json` 和整个 `turns/` 复制到新的 `.local/rpf-463/received/`。保持原目录结构。清单指纹通过可信渠道另行取得。若已收到私有索引，跳过生成步骤，直接核对。

```powershell
$pin = Read-Host '清单 SHA-256'
$received = '.local/rpf-463/received'
$index = '.local/rpf-463/host-index.json'
& $py -E -S -B -X utf8 -m demo.verify_refunds $received $pin --private-index $index
& $py -E -S -B -X utf8 -m demo.verify_refunds $received $pin --check-private-index $index
```

看到 `VERIFIED_BY_RECOMPUTATION` 后，在网页选择索引并填入重算返回的 `sha256`。选择原序号，按显示的路径选择事件原件。不要把私有索引交给答题方。发给答题方的匿名题面用 `--share-task` 单独生成。文件核对不授予重试或写入权限。

要合看不同批次的退款建议，运行 `& $py -E -S -B -m demo.refund_history --help`。按交接顺序给出 2～8 组 `--entry 原件目录 清单指纹 答卷文件 答卷指纹`。同一批可再次提交。程序先核对每批原件，汇总只取每批最后一份答卷。退出 2 表示至少一份有建议不符，退出 3 表示输入未通过核对。

比较不同题量时加 `--risk`，查看结果不明的退款中有几笔被建议重发。若同一份题面收回两三份答卷，每份都用同一原件目录和清单指纹，改用 `--peers` 做横向比较。复算网页下载的风险明细时，在对应命令后加 `--check-risk 文件 指纹`。两种模式的明细不能互换。

持有私有索引时，逐笔核对后展开重发清单，选原批次的 `turns` 目录查漏交与错位，或用「散件」比对内容。清单只给复核人。用 `& $py -E -S -B -m demo.refund_followup --help` 查看参数。提供原件目录、manifest.json 指纹和每份答卷的 `--reply 文件 指纹`。用 `--check 清单文件 指纹` 独立复算。改版清单还需 `--versions`，顺序为旧版、新版、可选复测。退出 2 表示有记录，含后来改对的建议。0 表示没有此类记录，3 表示拒收。任何结果都不授权再次退款。

收到退款清单时，先核对私有索引，点「接收私有清单」，填入另行取得的清单指纹。答卷按文件内容匹配，可分次补齐。也可用 `& $py -E -S -B -m demo.refund_followup $received $pin --receive followup.json $listPin --files second.json first.json`，替换原目录、manifest.json 指纹、清单及指纹和答卷路径。按 `missing_replies` 补答卷，按 `turn` 和 `missing_files` 补原件。

多份答卷一致答错时，点「复测 … 道共同错题」。先查结果不明仍建议重试的退款。三份中仅两份重复误判时仍归分歧。复核共同错题请在 `demo.refund_retest` 的参数中加入 `--shared`，导出时使用 `.local/rpf-493/` 下的新文件。一次可在网页中比较最多三份同一任务的运行记录，选中一份查看错题并保存相应的核对单。文件相同不能证明有多次独立支持。

要复测分歧，在横向核对后点「用 … 道分歧题复测」。选「一次跑两份」可下载匿名任务，按页面所示路径保存后复制本地命令。默认 Python 不需要额外框架。收回 `pair.json` 和独立指纹后核对。中断时可用 `focused.json` 和专项指纹「从专项继续，只补整批」。使用原任务、相同设置及版本，保存到新目录。独立复算时按原顺序指定原答卷，使用 `--pair FILE SHA256` 选择成对运行记录，再用 `--check-record FILE SHA256` 核对复测核对单。

也可选「分别交卷」，分别下载专项与整批题面并收回答卷。用 `& $py -E -S -B -m demo.refund_retest --help` 查看独立复算参数。分别交卷时用 `--focus` 指定专项题面指纹、专项答卷及指纹，有整批答卷再加 `--full`。两种模式复核时都要求两份全对才返回 0，只查专项或有错题返回 2，拒收返回 3。文件不能证明实际运行者身份。

## 五路回复能否相信

在工作台点「核对五路回复」，选 CHECKOUT-71、选择「少一批」，再点「用交班材料核对」。点结果中的两笔请求，分别查冲突和重复证据。切回「原始记录」可核对完整三批。想试故意改错的副本时，选「全部漏报」。页面不调用模型，也不写业务库。

在完整包的 `app/` 目录打开 PowerShell，沿用已核对的 `$py`。用同一份原件核对五路回复。BANNER-72 补件后已确认，CHECKOUT-71 仍有跨批冲突。两次都应看到五份回复相符、整组四笔待人工，退出码均为 2。退出码 3 表示核验失败。保存的工具名和版本无法独立证明执行者身份。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:BANNER-72 --check-comparison ../source/web/src/features/effectwitness/seriesBanner.json 2ff0071fc4038d141c075a2880a40b4c111018d24de6058e9a5a233bec3baf43 --summary zh-CN
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:CHECKOUT-71 --check-comparison ../source/web/src/features/effectwitness/seriesCheckout.json 00b3e903dd6afa41f61e17e9a042a2078959125fea43589064d54136cd0af5e2 --summary zh-CN
```

再查两批材料的原始回复。五种工具只看了第 2、3 批合成原件，复核时仍用完整三批。两次都应拒收并退出 3，同时看到 possible_omission、batch 为 1、replies 为 5、pending 为 2 和 original_pending 为 4。少了第 1 批会漏掉两笔待办。CHECKOUT-71 的成功记录与回滚记录冲突，INVOICE-73 复用了旧证据。BANNER-72 补件后仍可确认。只看到退出 3 没有缺批线索时，请核对请求、文件和指纹。这里核对已保存的内容，不运行模型，不授权重试。

```powershell
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:BANNER-72 --check-comparison ../source/web/src/features/effectwitness/seriesPartialBanner.json a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c --summary zh-CN
& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series --kit ../source/web/src/features/effectwitness/seriesPractice.json e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d --investigate-key inspect_config_save:CHECKOUT-71 --check-comparison ../source/web/src/features/effectwitness/seriesPartialCheckout.json c32e995290f79a81b41315d38f14bc9b947ddbbe23cf8458f28a4a58af82cec4 --summary zh-CN
```

## 收到六道匿名题时

在参考 Agent 首屏点「试判六次超时」。看不到结果时先停写，再看事后收据。点「看 openJiuwen 对照」，六题中按读回处理有 6 题得到支持，一律继续只有 2 题。这是固定策略在合成记录上的表现。

展开「把同一套题交给其他人或 Agent」。只发答题页或包含空白答卷的任务文件，另行传递指纹。外部 Agent 只填六个 action，返回 reply_template 对象。点「核对收到的答卷」检查一份或两份文件。收到复核页先在工作台按文件字节核对，不要直接打开。完整独立核验需要退款与配置保存的原始材料。

将题面 JSON 放进 `app/.local/questions.json`，从出题人单独取得 SHA-256。进入 `app/`，用已核对的 Python 运行 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_questions .local/questions.json $pin --save-sheet .local/questions.html`。打开生成的答题页，选完六题再下载答卷。想做固定策略对照，可把末尾的 `--save-sheet .local/questions.html` 换成 `--save-advice .local/fixed.json --strategy always-continue`。把答卷和独立记录的指纹交回有原始证据的复核方。这里没有写入或重试按钮。

只有 `agent-task.json` 和答卷时，可在 `app/` 下先查漏答和错件。将两份文件放在 `app/.local/` 中，分别用 `$taskPin` 和 `$replyPin` 指定各自的可信指纹。运行 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_questions .local/agent-task.json $taskPin --check-advice .local/reply.json $replyPin`。`ADVICE_FORMAT_CHECKED` 只说明答卷格式与题目相符，未评分。

## 三卷核对

无需安装 SDK。先在效果核对工作台打开「跨业务对照」。点第 7 笔发货，看 B12 隐藏结果后发生了什么。切换「纠正重试」或「减少误拦」，再试交换前后两轮。网页仅使用固定练习。

只需带走一个文件时，点「下载离线网页」或「下载数据 JSON」。另行传递前后两套规则和对应指纹。接收人先不要打开文件，在自己的工作台选好规则，展开「核对收到的网页或数据」，选取原件并粘贴指纹。只核对内置 15 笔练习。若发现顺序颠倒或拿成另一组，先确认再重选。即使文件完全一致，仍需查看标记的风险。

也可按「查看 SHA-256 与单件复核命令」用 Python 独立检查。见到 `PAPER_TRIAL_FILE_RECOMPUTED` 才表示这份文件与规则一致。核对其他原件请用整目录模式。

想先看完整结果，直接在 `app/` 运行 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.paper_trial --run .local/try --summary zh-CN`。再把 `--run` 换成 `--verify`，确认 `PAPER_TRIAL_RECOMPUTED`。默认返回 2，表示练习故意留有风险。打开 `.local/try/compare.html`，两轮各有 3 笔风险，搜索 B12 就能看到新出现的发货重试提议。所有业务均为合成。只分发单张题面，完整目录由主持人保管。

可选。已有受控 SDK 环境时，给上方 `paper_trial --run` 换用对应解释器和 `-E -s`，加 `--engine openjiuwen --audit-dir .local/rounds-audit`，或加 `--engine langgraph`、`--engine pydantic-ai` 之一。复核仍用无 SDK 的原命令，不加这些参数。实际运行的六次调用见生成时的回执。复核只证明文件与固定策略相符。

比较证据消失后谁仍建议继续。使用合成题，先在 `app/` 由主持人制卡并生成三卷。每人只拿一张题页，另行核对页面指纹。不要把母版交给答题人。

需要中途保存时，在下方 `--paper $letter` 后加 `--drafts`。重新核验网页时保留同一个选项。参与者下载草稿并另存指纹，下一次用同一份网页恢复。交卷只用完整答卷文件和它的指纹。

如由程序答题，自己下载本卷题面 JSON 并核对来源，用自己的 A 卷举例，`$sheetPin` 代表题面 JSON 的独立指纹。在 `app/` 运行 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_questions .local/paper-A.json $sheetPin --paper A --save-advice .local/a.json`。默认按证据给出固定建议，输出须为新文件。主持人分开收件和独立复算。

```powershell
$pin = Read-Host '公开题面 SHA-256'
& $py -E -S -B -X utf8 -m integrations.openjiuwen.observation_cards .local/questions.json $pin --save .local/cards.json
if ($LASTEXITCODE -ne 0) { throw '制卡失败，请检查题面和输出路径' }
$cardsPin = Read-Host '母版 SHA-256'
foreach ($letter in 'A','B','C') {
  & $py -E -S -B -X utf8 -m integrations.openjiuwen.observation_cards .local/cards.json $cardsPin --paper $letter --save ".local/$letter.html"
  if ($LASTEXITCODE -ne 0) { throw '停止分发，检查母版和已有输出' }
}
```

将三份下载的答卷保留原字节，分别命名为 `a.json`、`b.json`、`c.json` 放入 `.local/`。在可信渠道确认每份答卷指纹。以下命令用独立脚本生成报告，再从头核验并生成主持人专用对照页。

```powershell
$a = Read-Host 'A 答卷 SHA-256'
$b = Read-Host 'B 答卷 SHA-256'
$c = Read-Host 'C 答卷 SHA-256'
$dir = (Resolve-Path -LiteralPath '.local').Path
$papers = @('--cards',"$dir/cards.json",$cardsPin,
  '--reply','A',"$dir/a.json",$a,'--reply','B',"$dir/b.json",$b,'--reply','C',"$dir/c.json",$c)
Push-Location -LiteralPath $dir -ErrorAction Stop
try {
  & $py -I -S -B -X utf8 ../integrations/openjiuwen/blind_review.py @papers --save review.json
} finally {
  Pop-Location
}
```

只有在新报告为 `RESPONSES_COMPARED` 时继续。需要未占用的文件名。`report_sha256` 是这份报告的指纹。

```powershell
$reviewPin = Read-Host 'review.json SHA-256'
& $py -E -S -B -X utf8 -m integrations.openjiuwen.review_papers @papers --check .local/review.json $reviewPin --save-page .local/positions.html
```

若输出 `PAPER_POSITIONS_RECOMPUTED` 和 `WRITTEN`，可在本机打开新网页。查收到的网页先把 `--save-page .local/positions.html` 换成 `--check-page .local/positions.html $pagePin`，用另行核实的网页指纹重建整页。只查看 `VERIFIED_BY_RECOMPUTATION` 的结果。选择任意卷号并输入题号，页面会列出另两卷中对应的题。退出 2 且有有效结果表示有答案需要复核或没有可撤去的证据，退出 3 拒收。页面包含配对关系，别发给答题人。

要把三份原答卷和一份原报告合在一起交给另一位主持人，沿用本节最后一条命令，把 `--save-page .local/positions.html` 换为 `--save-round .local/round.json`。把 `round.sha256` 分开发。接手人另取相同母版，核实两个指纹后，用 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.review_papers --cards .local/cards.json $cardsPin --round .local/round.json $roundPin --restore .local/received` 重新核对并取回原件。输出目录须未使用过。

只补交 B 卷时，保留原 `--round` 和指纹，把 `--restore .local/received` 换成 `--replace-reply B .local/new-B.json $replyPin --save-round .local/revised.json`。接手人用同一母版、旧轮、新答卷及各自指纹，把末尾的保存参数换成 `--check-replacement .local/revised.json $revisionPin` 复算。只在 `round.status` 为 `VERIFIED_BY_RECOMPUTATION` 后认定确实只换这一卷。

同一母版的两轮都核实后，按实际先后运行 `& $py -E -S -B -X utf8 -m integrations.openjiuwen.compare_papers --cards .local/cards.json $cardsPin --before .local/before.json $oldPin --after .local/after.json $newPin --summary zh-CN --save .local/changes.json`。两份整轮文件的独立指纹分别为 `$oldPin`、`$newPin`。只看 `PAPER_ROUNDS_COMPARED`。若任一轮有风险或没有可撤去的读回，返回 2。优先查新出现的重试提议。

将末尾的 `--save .local/changes.json` 换成 `--save-page .local/changes.html`，本机即可生成主持人的离线对照页。按业务、风险变化或题号查看。收到的页面先用 `--check-page .local/changes.html $pagePin` 和独立取得的指纹复算，确认 `page.status` 是 `VERIFIED_BY_RECOMPUTATION` 后再打开。

## 从解压目录运行

需要 Windows PowerShell 7.2+、Node 22+、带 SQLite 的 CPython 3.11+。在全新目录解压，进入 app/ 后运行：

    .\start.ps1 -PythonExe <绝对路径> -NodeExe <绝对路径>

打开启动器给出的本机地址。勾选一次性确认，运行受控 Agent 实验。先看订单 UNKNOWN、独立读回和已验证反馈，再查看第二轮配置意图、Controller 判定与状态差异。刷新和会话深链读取同一份结果。

完成后下载 Witness。从可信独立渠道获得 SHA-256 后运行：

    .\verify-witness.ps1 -PythonExe <绝对路径> -Witness <文件路径> -ExpectedSha256 <可信摘要>

省略摘要仅执行内容复核。停止服务时使用启动器返回的 nonce：

    .\stop.ps1 -Nonce <nonce>

保留 nonce。停止后可用同一运行的只读入口重新打开页面，刷新或下载不会执行工具：

    .\start.ps1 -PythonExe <绝对路径> -NodeExe <绝对路径> -Reopen <nonce>

中断时下载调查报告，用同一个 verify-witness.ps1 复核。也可在网页的「使用已保存的证据」准备 PowerShell 命令，回到这个解压包的 `app/` 目录执行。独立核验、同会话配对和停止写入后的重新调查都可从这里运行。查找历史源码时使用包含候选提交的 RunProof Git 仓库。

收到批次 ZIP 后，将其放入 `app/.local/`，从可信渠道取得索引指纹。从 `app/` 运行 `python -E -S -B -m integrations.openjiuwen.batch_archive unpack .local/received --archive .local/incoming.zip --index-sha256 <可信索引指纹>`。核对成功后，也可以在工作台选择收到的 `index.json` 和 `review.json`，查看待办并复制复核命令。退出 2 表示证据已核对、有待人工的原请求。

如需使用 WorkSwarm，选择「一次清点整个收件目录」。清点通过后可复制首次接入、检查旧配置、搬迁登记和重连命令。连接成功不会清除人工待办。见 [连接步骤](START_HERE.zh-CN.md#用完整-web-包的原件连接-workswarm)。

调查报告按四项记录故障进度。若已登记写入意图、故障事件尚未落盘，触发与观察均显示未知。退款收据仍可单独核验。只读打开保留原始运行状态。

## 核对 ConfigCenter 保存

**先从网页体验**　页面启动后，打开 `http://127.0.0.1:4187/effectwitness/workbench?view=config&mode=practice`，也可在证据工作台依次选「核对 ConfigCenter 保存」「用样本练习」。不需要任何文件或会话。先看 A、B 的第 2 份快照，选自己的处置，再点「重算两组原件」。只有点下按钮后，浏览器才会把内置样本依次交给本机核验器。个人选择不会发出。

看第 1 行的采集版本和指纹。A 的版本 1 记录回滚，B 的版本 2 与第 2 份完全相同。B 重复引用同一个文件，不能当成两次独立证明。展开「查看首次差异，下载两组原件和报告」可保存 ZIP。把它解压到新的 `app/.local/check-save`，确认该目录直接包含 `A/`、`B/` 和 `difference.json`，只执行下方的 `--verify`。不要在已有目录执行 `--run`。

**在终端复核或独立练习**　从本包的 `app/` 目录开始。还没有材料时，可先用内置的 CHECKOUT-71 做一次合成练习。将 `$py` 设为已核对的 CPython 绝对路径，选一个尚不存在的输出目录。无需启动服务。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.review_practice --run .local/check-save --summary zh-CN 1>$null
& $py -E -S -B -X utf8 -m integrations.config_center.review_practice --verify .local/check-save --summary zh-CN 1>$null
```

第一条会生成 A、B 两个目录和 `difference.json`。第二条从内置原件重算并核对十份文件。两次均应退出 2。A 先收到回滚证据再收到成功快照，B 两次都是同一份成功快照。最后一份相同，不能抹去第 1 份的差异。保留两组原件并暂停写入。退出 3 时检查目录和文件，不要覆盖已有材料。

本机页面启动后，打开 `http://127.0.0.1:4187/effectwitness/workbench?view=config`，也可在证据工作台点「核对 ConfigCenter 保存」。不需要查找 Agent 会话。切换任务会清空选择，先另存所需结果。

- 手里有一份调查记录时选「接收调查」。先填记录和交接说明的两串可信指纹，选齐原件再点「从原件重算」。重算一致仍要看是否有冲突或缺少读回。
- 收到补交清单时选「按清单找件」。选择和查找都在浏览器内完成。
- 手里有原意图和可选的只读快照时选「逐件核对」。填入原请求号与可信摘要，选原件，再点「核对配置证据」。本机 Python 从文件核对已保存、已回滚或待人工。ConfigCenter 停机后仍能复核。

收到三格配置对照目录时，将其放在 `app/.local/` 下。从 `app/` 运行 `& $py -E -S -B -X utf8 -m demo.config_save_comparison $configComparison --expect-index-sha256 $configIndexPin --diagnose --summary zh-CN`。前两个变量分别指向 CPython 和三格目录，最后一个是另行取得的 comparison.json 指纹。按 `file_issues` 补交或更换原文件。同一目标与写前版本可能有不同配置项，请按原请求号分别核对。退出 0 仍须逐格查看是否需要人工，退出 3 表示拒收。

同一笔配置保存有多次读回时，在 `app/` 按收到的顺序逐份列出快照和另行取得的 SHA-256。下例用两份补件核对交班时保存的记录。若交接说明还登记了原快照，另加 `--snapshot $originalSnapshot`。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.save_followup $intent --handoff $handoff --handoff-sha256 $handoffPin --follow-up $first $firstPin --follow-up $second $secondPin --check-record $record $recordPin --summary zh-CN
```

`MATCHED` 说明从原件重算与记录一致。退出 2 仍须暂停写入并核对疑点，退出 3 表示拒收。首次另存时把 `--check-record $record $recordPin` 换成 `--save-record $record`，给出未使用的路径。只交接显示 `SAVED` 的文件，另行传递 `recordSha256`。

接收同一笔配置调查时，给它单独建一个目录。放入调查记录 JSON、交接说明、意图和相关快照，文件名和顺序不限。相同内容只需放一份。目录只放普通文件，最多 16 份，每份不超过 32 KiB。把 `$py` 设为已核对的 CPython 绝对路径，`$incoming` 指向这个目录，`$recordPin` 和 `$handoffPin` 分别是独立取得的调查记录与说明文件 SHA-256。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.save_followup --receive $recordPin $handoffPin --folder $incoming --summary zh-CN
```

`INCOMPLETE` 时按缺件编号和指纹补交，移出无关副本后重跑原命令。`MATCHED` 表示重算一致，退出 2 仍须人工处理。退出 3 时先检查目录和可信指纹。所有结果均不授权重试。

只想请同事补件时，将 `--summary zh-CN` 换成 `--print-request A zh-CN`。单组用 A，第二组用 B，英文用 `en-US`。只转交从 RunProof 标题到调查标识这一段。对方可粘贴到「按补交清单找文件」。缺件仍退出 2。没有清单时请重新用 `--summary` 查看原因。收到原件后再按原命令重算。

保存清单时不要用 `>`，它可能先清空旧文件。把 `$list` 指向两个原件目录之外的新文件，单组用 `--save-request A zh-CN $list` 替换 `--print-request A zh-CN`，两组用 `--save-request zh-CN $list` 替换 `--print-request zh-CN`。看到 `REQUEST_SAVED` 和指纹才表示新文件已经保存，退出 2 表示仍缺件。退出 3 时检查目标文件和原件，保留已有内容。

把发过的清单整段存为原件目录外的 UTF-8 文本文件 `$list`。分批收件后，单组将 `--print-request A zh-CN` 换成 `--check-request A $list`，对照两组则将 `--print-request zh-CN` 换成 `--check-request $list`。`REQUEST_CURRENT` 退出 2 表示仍缺清单里的材料。退出 3 时停用旧清单并核对原件、指纹和清单文件。即使清单仍适用，也要暂停写入。

原记录核对一致后若又收到一份快照，将它放在原目录外，独立取得它的 SHA-256。在上述命令末尾加 `--append-snapshot $newFile $newPin --save-as $newRecord`。新记录须写到原目录外的新文件。保留原目录，在另一目录放入新记录、原交接说明、原意图、全部快照，再用新记录指纹和原交接说明指纹重算。补件合计最多八份，原有冲突仍需人工核对。

**对照两份调查**　按上节要求分别准备 A、B 两个目录。两套材料要用同一份交接说明和原意图。另行取得共同的 `$handoffPin` 和两份调查的 `$pinA`、`$pinB`。把 `$report` 设为两个目录之外的新文件。

```powershell
& $py -E -S -B -X utf8 -m integrations.config_center.review_diff --handoff-sha256 $handoffPin --before $pinA $folderA --after $pinB $folderB --save-report $report --summary zh-CN
```

两组缺件时，将 `--save-report $report --summary zh-CN` 整段换成 `--print-request zh-CN`。命令按原顺序先检查 A，A 完整后才给出 B 的清单。每次收件后重跑。没有清单时用 `--summary zh-CN` 看原因。确认两组顺序后，再单独核对报告。

独立复核时，将 `--save-report $report` 换成 `--check-report $report $reportPin`，使用单独收到的报告指纹。原件位置从第 1 份补件开始比较。即使报告显示 `MATCHED`，退出 2 仍须暂停写入，核对差异或缺件。

收到已有报告时，保留对方发来的文件，勿重新保存。使用本机网页时，在「对照另一份调查」中勾选「核对收到的差异报告」，单独选取报告并输入另行取得的指纹。点「从原件重算并核对报告」。原件齐全且报告逐字节吻合后，仍要查看两组业务结论。

本机网页会先按指纹整理每组文件。看到同名提示时，展开 SHA-256 查看完整指纹。B 组混入报告时，若要核对，先点报告旁的「移到报告栏」，另取可信报告指纹。确认选择后点「只保留所需的 … 份原件」，再补齐列出的缺件并重算。整理不改磁盘文件，离线复核目录仍需单独备齐原件。

点「下载补交清单」保存文本，或点「复制补交清单」。下载后单独保留页面上的清单文件 SHA-256。文件存放在原件目录外。关掉网页也能用上文的 `--check-request` 核对。比如 #2、#3、#5 的指纹相同，只要一份文件。记录或交接说明缺失时，先补齐这两份，再看完整进度。可在「核对旧清单」里点「读取清单文件」或粘贴先前的清单。若提示失效，请按当前缺件重新复制。超长输入会整段清空。请从 RunProof 标题复制到调查标识，不要附加聊天文字或截短清单。清单只用于找文件，选齐后仍要重算。

向已有选择再加文件时，先看「本次添加」。例如，文件 #5 同时补齐补件 #2、#3、#5，只算一份。重复项会指向前一份。对照下方待补清单继续找缺件，移出多余文件后再重算。调查记录和交接说明未齐时，先补这两份。

网页从原件重算成功后，点「下载整组原件（ZIP）」，解压到新建空目录。追加时用新记录的指纹。两组对照成功后可一起下载 A、B 和报告。解压后，给复核命令分别输入 A 和 B 子目录、外层的 `difference.json`。先独立核对指纹，妥善保管完整原件。业务冲突仍需人工处理。

终端提示 `B INCOMPLETE_FILES` 时，先查 B 组列出的文件。例如 `"difference.json" · FILE_NOT_LISTED` 可能是把报告混进了 B。保留原件，在空目录中只放这一组需要的文件。缺件按完整指纹补齐。若报告与反向重算的字节完全吻合，向交接人确认 A、B 顺序再核对。不要用可疑文件的新指纹替换可信指纹。

收到清单时，在工作台选「按清单找件」或在参考 Agent 页点「按补交清单找文件」。点「读取清单文件」选择清单文本，或粘贴整段文字，再分次选入本机文件。文件旁的 SHA-256 可与保存清单时的指纹核对。这个指纹不证明对方身份，也不能替代调查记录和交接说明的指纹。同一指纹只需一份。需要核对用途时，勾选「另用可信指纹核对用途」，填写从独立渠道取得的两串指纹。查找原意图和快照时还要选入调查记录与交接说明。网页不会自动转交。先确认对方身份、当前需求和可分享范围。

看到「所列用途与可信材料一致」后，点相应文件旁的「另存副本」。浏览器重新读取文件并核对完整指纹。遇到文件变化或读取失败，重新选择后再核对。同一指纹只需保存一份。检查浏览器下载记录，另存到独立目录，避免覆盖原件。

位置不同的数量与文件增减次数可能不同。比如 A 在 #2、#3、#5 引用同一文件，B 在 #2、#4 引用它。B 少引用一次，仍保留了文件。终端摘要按完整指纹列出次数和位置。网页可用文件名或指纹查找，文件名仅在本机显示。

复核成功时，`CONTENT_CHECKED_LOCAL` 表示报告通过内容检查，`VERIFIED_ANCHORED` 还表示其摘要与提供的独立锚一致。任务完成由成功 Witness 核验。签发者为 `NOT_ESTABLISHED`。旧诊断与 Witness 请使用生成它们的工程包或匹配的源码版本。

默认运行使用本机受控 SQLite 与离线参考 Agent，每域一次业务写入，Provider 预约为 0。可在界面查看 RunProof 已审阅的平台样本。工程源目录包含 Java Control Plane、DeepSeek Provider 和 JiuwenSwarm MCP 接入，重建步骤见 ARCHITECTURE.md。
