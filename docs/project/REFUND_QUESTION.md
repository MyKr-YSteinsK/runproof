# 交班说的是哪笔退款

三笔都是 25 元。财务说第一笔已经记账，发起人问的却可能是第二笔。**先用发起人保留的记录确定要查哪一笔，再去核对财务的说法。** 同事转述的请求号、回执和工具推荐的编号都不能代替这一步。

**编号只在各自的原案里有效。** 下面的文字练习中，`R-48672950` 对应第 2 笔，结果仍待核实。[现场调查的三笔新请求](REFUND_DESK.md#从交班话先定位申请)中，第 2 笔已经回滚。不要按序号把两场接起来。要从交班话一直查到交易，用调查台向发起人索取本场登记，再交两份文件。

已拿到发起登记和几份同名附件时，[核对收到的工单和事件记录](REFUND_COLLECTION.md)。只补缺件。某一份与原件相符，仍须查看其余文件是否属于这笔退款。

## 在网页上试两种答复

从可信源码[启动本地工作台](../项目源文件/RUNBOOK.md#本地-reference-agent)，进入 `/effectwitness/agent`，点「只收到交班话」。选「三笔同额练习」。这里使用固定合成材料和本机规则，无需模型密钥。

1. 保留预填的交班话，发起人登记一栏留空。点「先看还缺什么」。三笔都符合金额，页面要求补问，不给出候选清单。
2. 点模拟答复 `R-48672950`。发起人问的是第 2 笔，交班中提到的编号和回执却来自第 1 笔。当时读不到业务结果，结束后才看到这笔自己的回执。仍需人工复核，不能重退。
3. 保持交班话不变，改点 `R-E02ED826`。这次指向第 1 笔，决定时已能确认记账。页面会提醒该编号恰好重复了转述。核实它来自独立记录，不能仅仅把第一栏的编号复制到第二栏。
4. 把两个代号分行填入，点「按发起记录查单」。两项登记冲突，停止选单，也没有旧工单可下载。

练习编号只用于本例。可改写合成文字，改动会清空上一次答复。工具只提取明确的人民币金额、请求和回执代号，未解释的时间、语义和指示不能作为证据。即使金额只匹配一笔，仍需要发起记录。

## 用普通 Python 重现

在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。以下 PowerShell 7 示例中，`$py` 是该解释器路径，输出目录须为新目录。退出 2 表示需要补问或复核，3 表示输入或核验失败。退出 0 也没有写入授权。

```powershell
$note = '昨天那笔 25 元，财务说回执是 T-09A97A04，对应 R-E02ED826，能再退一次吗？'
$q = @('-E', '-S', '-B', '-X', 'utf8', '-m', 'demo.refund_question')
& $py @q ask --practice --note $note
if ($LASTEXITCODE -ne 2) { throw '只知道交班说法时应先问发起人' }
$reply = @('--practice', '--note', $note, '--original', 'R-48672950')
$found = & $py @q ask @reply --out .local/note-practice
if ($LASTEXITCODE -ne 2) { throw "第 2 笔应转人工。$found" }
$answer = $found | ConvertFrom-Json
$answer.selected
& $py @q verify @reply --file .local/note-practice/answer.json --expect-sha256 $answer.answer_sha256
if ($LASTEXITCODE -ne 2) { throw '复算应保留转人工的结论' }
```

`LOCATED` 只表示找到了请求。核对 `selected.decision` 看当时能证实什么，`after_close` 表示事后有没有查到该笔回执。另看 `discrepancies`。例如 `OTHER_RECEIPT` 指向另一笔，`UNKNOWN_RECEIPT` 是在这批里没找到。两者都要复核。外部 Agent 可用 `--suggestion R-…` 提议要查的请求，只有建议没有原件时仍会补问。原工单本身不随这段话改变。

## 换成已保存的合成会话

使用一场[按 A、C、B 保存的三笔会话](REFUND_ORIGIN.md#跑一次对照)，保留 `$session` 和 `$saved.manifest_sha256`。接手其他人的会话时，从可信渠道单独取得清单指纹。下面用同一个目录模拟两位操作者，便于检查输入和结果。

```powershell
$q = @('-E', '-S', '-B', '-X', 'utf8', '-m', 'demo.refund_question')
$batch = @('--session', $session, '--expect-manifest-sha256', $saved.manifest_sha256)
$index = & $py @q export @batch --out .local/note-index
if ($LASTEXITCODE -ne 0) { throw "会话未通过。$index" }
$pin = ($index | ConvertFrom-Json).directory_sha256
$pin
& $py @q check-directory @batch --file .local/note-index/directory.json --expect-sha256 $pin
if ($LASTEXITCODE -ne 0) { throw '目录与会话不一致' }
```

`directory.json` 是**整批私有材料**，含各笔合成代号、当时可读的记录和事后回执代号。网页「核对自己的合成会话」会把它和问题送到本机核验器。选择文件并填入另存的目录指纹。网页检查目录结构、指纹和对应关系，终端 `check-directory` 还能回到整场原会话重建目录。只用脱敏合成材料。

发起人按[准备工单](REFUND_ORIGIN.md#不记得第几笔时怎么接手)提供 `$ticketPath` 与独立取得的 `$ticketPin`。网页勾选「用发起人的原工单核对」，选择该文件并填入工单指纹。也可使用以下命令。

```powershell
$target = @('--note', '昨天那笔25元，财务说退过了。', '--ticket', $ticketPath, $ticketPin)
$result = & $py @q ask @batch @target --out .local/note-request
if ($LASTEXITCODE -ne 2) { throw "此例的原判断是待查。$result" }
$checked = $result | ConvertFrom-Json
if ($checked.selected.ticket_sha256 -ne $ticketPin) { throw '原工单指纹不符' }
& $py @q verify @batch @target --file .local/note-request/answer.json --expect-sha256 $checked.answer_sha256
if ($LASTEXITCODE -ne 2) { throw '复算未保留原判断' }
```

也可在 `--original` 后给出发起人保留的请求代号、`ticket:<原工单指纹>` 或 `events:<原事件指纹>`，重复参数可提供多个不同依据。文件与登记合计最多三项，必须全部指向同一笔。网页每行一项，附上的文件算最后一项。**任何人拿另一笔真实工单冒充发起记录，单凭文件指纹都无法识别。** 应向发起方核实委托范围。

## 交给下一班

| 收到什么 | 可以查什么 |
| --- | --- |
| `answer.json` 和独立指纹 | 另存交班原话、当时所给的发起记录及顺序。网页勾选「复核别人发来的网页记录」，填回原输入和指纹，看到「核对记录逐字节一致」才算对上。原文、空格和换行也要一致。记录文件本身留在浏览器内。 |
| `ticket.json` 和原工单指纹 | 可用[原有入口](INVESTIGATION.md#只用普通-python)独立核验当时的判断。工单本身不包含转述的疑点。要检查交班话为何有误，还需要上面的核对记录。 |
| 原会话、清单指纹和这次输入 | 终端 `verify` 从原会话复算，按原输入重建核对记录。带 SDK 轨迹或外部建议的记录走终端，并提供相同的建议。核验不再启动 SDK。 |

## 复跑选单对照

从同一批已保存的合成会话取三类 25 元退款各一笔，按[固定题目与答复](../../integrations/openjiuwen/inquiry/question_cases.py)跑 20 题。有至少两套完整样本时，再用最后一套完整样本换一种说法，共 40 题。每题最多收到一次答复。练习没有真实人员和在线模型。

```powershell
$trial = & $py @q study @batch --out .local/note-study
if ($LASTEXITCODE -ne 0) { throw "请核对三类会话是否齐全。$trial" }
$measured = $trial | ConvertFrom-Json
$measured.groups.first.totals
& $py @q check-study @batch --file .local/note-study/study.json --expect-sha256 $measured.study_sha256 --page .local/note-study/index.html
if ($LASTEXITCODE -ne 0) { throw '对照复算失败' }
```

看到 `page_checked` 为真后，在本机打开 `.local/note-study/index.html`，展开前三题。交班话相同，答复不同，分别对应记账、当时查不到、回滚。页面可切换中英文，不需要网络。接收方应向运行者单独取得 `study.json` 的指纹。省去 `--page` 时只核对数据文件。

要同时实跑 openJiuwen，在 `study` 命令加 `--sdk-python $sdkPy` 并使用新的输出目录。单笔 `ask` 也接受这个选项。仅用[锁定且已核对的本机环境](../项目源文件/RUNBOOK.md#准备-openjiuwen)。确认目标后才派发，框架只收到该笔请求和逐步工具反馈。检查命令会重算每一步，不能单独证明是谁运行了程序。指标和局限见[选单对照结果](STAGE_CLOSEOUT.md#同一句交班话会指向哪笔退款)。
