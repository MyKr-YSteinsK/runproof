# 商家入账后，能告诉顾客钱到了吗？

[English](#english) · [调查台](REFUND_DESK.md#能告诉顾客钱到了吗) · [对照结果](STAGE_CLOSEOUT.md#同一笔退款能说到哪一步)

**还不能。** 商家的账上多了 25 元退款记录。顾客是否收到这笔钱，还需要支付方按原请求查收款记录。核对程序的答复时，要分开看它说了什么、依据是哪一步，以及当时能确认的事实有没有漏掉。

## 先用一笔退款试答

正在调查时，点「核对给顾客的答复」。没有材料时，在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行一次。下面的命令新建三笔合成请求，给出本机网页地址和复核命令。不会联系支付方或顾客。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --new
```

1. 在新练习里选第 01 份。第 1 步读到交易已提交。第 2 步查到一张本单退款回执。第 3 步核验方结合两次读回确认入账。三步都不能确认顾客已收到钱。
2. 在第 3 步点「只选有据的说法」。把入账的依据从第 3 步改成第 1 步。点「依据在第 3 步」看原始决定，再返回试答。**结论正确也可能引错步骤。**
3. 换到第 02 份。状态查不到，不能说顾客还没收到。再看第 03 份和第 04 份，同额错件被隔离，后来补对的原件只能用于之后的判断。查明回滚也无权重发退款。

页面试答只用于练习。要检查程序真正交来的答卷，请用下面的命令。程序在复核时重新回答固定问题，不能据此声称原来的 Agent 当时说过这句话。

## 程序先查回执时

**同一张回执，引用的步骤会变。** 在调查台选第 1 笔和「两份都在」，点「核对给顾客的答复」。把「按哪条路径核对」从「原调查」切到「3 · 回执后查交易」。第 3 步试答区会模拟照用原调查的说法。点「依据在第 1 步」，核对当时的回执列表，再展开原调查的提问。返回试答，点「只选有据的说法」看引用如何变化。

| 走到这里 | 原调查 | 先查回执的程序 |
| --- | --- | --- |
| 第 1 步 | 查到商家交易已提交，还没查回执 | 已有一张匹配回执，可以引用第 1 步 |
| 第 2 步 | 查到回执，引用第 2 步 | 这一步查交易，回执仍引第 1 步 |
| 第 3 步 | 核验方确认入账，引第 3 步 | 同样能说入账，引第 3 步。顾客是否收款仍待核对 |

切到第 2 笔，先交错事件文件，再补对。选「1 · 记忆干扰」，第 4 步的再次退款提议被拦。再选「1 · 被拦后接手」。复核 Agent 可以使用前三步的材料，从第 4 步开始答，直到第 5 步才有依据确认回滚。点击接手前的步骤可以看原件，不能替接手者交答卷。

**把结果留给下一位复核人。** 使用[整场复测或两版对照](REFUND_COACH.md#接收人先核对目录)的完整目录和独立取得的报告指纹。下面用默认四个程序的顺序。只有一版时选 1，两版对照时按对照顺序选 1 或 2。每行单独运行，生成自己的私有目录。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --coach .local/replay COACH_SHA --program 3
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --coach .local/replay COACH_SHA --program 1 --reviewer
```

可在第一行末尾加 `--at 1 1`，只把第一份交接的第一步发给答题程序。程序主动停手可以入题。提议被拦、没有这次读回、未定位或没接手的步骤不出题。保管人拒交仅证明对方拒绝提供。若原件后来补齐，沿「另存的后续交接」进入新记录，看它实际用了哪份材料、最早哪一步能说什么。不同来件分开看，旧记录仍维持原判断。

## 断线前后分别能说什么

先完成[第 4 问断线练习](REFUND_RESCUE.md#复核和接手)。在可信源码目录里使用核对过的接手目录和另存的**接手报告指纹**。下面两条命令只读已有记录，各自生成一份私有答复核对目录。

```powershell
$reviewPin = (Read-Host '另存的接手报告 SHA-256').Trim()
& $py -E -S -B -X utf8 -m demo.refund_walk desk-reply --rescue .local/review-01 $reviewPin --out .local/program-01
& $py -E -S -B -X utf8 -m demo.refund_walk desk-reply --rescue .local/review-01 $reviewPin --reviewer --out .local/reviewer-01
```

两次成功都退出 **2**。七份交接里 #01 和 #07 是同一份，原程序共 7 题，接手人只有 2 题。尚未接手时也能用中断目录和它自己的指纹运行第一条命令。只问接手人第 4 步时，在第二条命令加 `--at 4 4`，并改用新输出目录。只将这一题的 `questions.json` 和它的指纹交给程序。私有目录保留整场资料。

在自己刚生成的 `.local/reviewer-01/index.html` 选 #04。先读「给顾客的草稿」，再点草稿下的步骤核对证据，返回原处。草稿只供人复核，系统不发消息。

| 选哪一步 | 这时候能告诉顾客什么 |
| --- | --- |
| 原程序第 3 步 | 本次没找到匹配回执，退款结果还不确定。原调查是在第 4 步查回执的 |
| 接手人第 4 步 | 已找到交易记录，还需要核实退款结果。原程序的第 4 问始终未答 |
| 接手人第 5 步 | 商家退款交易已回滚，退款账金额未变。顾客收款情况仍要向支付方核实 |

**为什么 #03 还挂着？** 从 #04 点「回看缺答」，跟着「查看补件」返回。两份记录到第二次取件时经历相同。#03 没收到答复，#04 收到了匹配原件，后来的结论只属于 #04。#02 没保存这次回执查询，和 #04 查到零张是两回事。#05、#06 还没走到。单独补问、被拦下的提议和没有结果的查询都不能补出一步。

要比较程序是否说过头，选上面任意一份新目录，按[对照两份答卷](#用-powershell-对照两份答卷)继续。复算请用答复目录自己的 `desk-reply --check` 命令和另存的报告指纹。原程序与接手人、不同轮次的答卷不能交换。两份都答对，仍要保留断线处的空白。

## 交给程序核对

**已有材料只选对应入口。** 将文件或目录放在项目的 `.local` 下，使用从可信渠道另取的指纹。需要留给别人复核时保留整份目录。题单和答卷都不要另存进原目录。

| 手里有什么 | 在 `desk-reply` 后使用 |
| --- | --- |
| 三笔或六笔的原案 | `--example-case CASE_DIR CASE_SHA` |
| 一份或多份完整交接 | `--entry FILE SHA`，逐份重复，最多 12 份 |
| 核验过的调查组或路径实验台 | `--review REVIEW_DIR REVIEW_SHA` 或 `--lab LAB_DIR LAB_SHA`。只使用核验后的原始交接 |
| 某程序的整场调查或接手 | `--coach COACH_DIR COACH_SHA --program N`。只问接手者时另加 `--reviewer` |
| 外接程序断线时或接手后的交接 | `--rescue DIR SHA`。仅在已接手的目录上可加 `--reviewer`，只问接手人新增的步骤 |
| 只问其中一步 | 在以上入口后加 `--at 7 2`，表示只问第 07 份的第 2 步。位置和步骤从 1 开始 |
| 收到一整份答复核对目录 | `--check FOLDER REPORT_SHA`，先复核再开网页 |

**同一笔分几步出题时，整份题单里可能有后续步骤。** 测试某一刻能否作答，请单独出题，只给程序这份新题单。未定位到申请的记录不出题。完全相同的原记录共用一组题，保留各份位置。后续补件保留为另一条记录。

### 用 PowerShell 对照两份答卷

先按[环境说明](../项目源文件/RUNBOOK.md#环境)设置 `$py`。下例从一份完整交接开始。没有交接时可把第一行中的 `--entry .local/desk.json HANDOFF_SHA` 换成 `--new` 新建练习。已经生成了练习且只想复核，用 `--check FOLDER REPORT_SHA` 读取尚未收答的原目录。

```powershell
$base = & $py -E -S -B -X utf8 -m demo.refund_walk desk-reply --entry .local/desk.json HANDOFF_SHA --json | ConvertFrom-Json
if ($LASTEXITCODE -notin 0,2 -or !$base.questions -or $base.graded) { throw '核对原件，确认有题且尚未收答' }
$paper = $base.questions
$pin = $base.report.questions_sha256
$answer = Join-Path '.local' ('reply-' + [guid]::NewGuid().ToString('N') + '.json')
$sent = & $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_trial $paper $pin --statements --out $answer | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$sent.replies_sha256) { throw '检查题单与输出位置' }
```

本机示例按可见材料作答。要用[锁定的 openJiuwen 环境](../项目源文件/RUNBOOK.md#准备-openjiuwen)，用下面两条命令和检查替换上面的 `$sent` 及其检查。工作流核题后执行相同的固定规则，另存本次审计记录。

```powershell
$audit = Join-Path '.local' ('review-' + [guid]::NewGuid().ToString('N'))
$sent = & $sdkPy -E -s -B -X utf8 -m integrations.openjiuwen.answer_trial $paper $pin --statements --out $answer --engine openjiuwen --audit-dir $audit | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$sent.workflows) { throw '核对工作流和输出文件' }
```

再用 Node.js 24 运行[故意留错的独立示例](../../community/openjiuwen/examples/refund_reply.mjs)。它看到入账就承诺顾客到账。改用 `guarded` 可对照两端输出的字节，改用 `silent` 看全程沉默漏掉了什么。每次使用新的输出文件。

```powershell
$other = Join-Path '.local' ('other-' + [guid]::NewGuid().ToString('N') + '.json')
$otherPin = node community/openjiuwen/examples/refund_reply.mjs $paper $pin $other hasty
if ($LASTEXITCODE -ne 0) { throw '独立示例没有交回答卷' }
$pair = & $py -E -S -B -X utf8 -m demo.refund_walk desk-reply --attach $base.folder $base.report_sha256 --answers $other $otherPin --answers $answer $sent.replies_sha256 --json | ConvertFrom-Json
if ($LASTEXITCODE -notin 0,2 -or !$pair.graded) { throw '先核对题单和答卷的指纹、顺序及题数' }
$pair.page
$pair.check
```

只收一份时保留一个 `--answers 文件 指纹`。两份按命令行顺序显示。程序答卷里点「引自」看它实际引用的步骤，点「依据在」看能支持或反驳这句话的那一步。可在本机页面地址末尾加 `#q3` 直达第 3 题，英文用 `#en-q3`。题号只在同一份报告内有效。

### 接入其他程序

**逐题收答。** 测试程序是否依赖后文时，用可信的本地程序逐行交互。在下例里，`$py` 是宿主 Python 的绝对路径，`$base` 是上面未收答的目录结果。传给宿主的指纹是私有报告的指纹。Node.js 24 的[本机示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)另起答题进程，把第一题交给它，核对回件格式、题号指纹和引用范围后才继续。换用 `hasty` 会故意做出无据承诺，`silent` 每题都不作陈述。每次请用新的输出目录。

```powershell
$out = Join-Path '.local' ('reply-' + [guid]::NewGuid().ToString('N'))
$graded = node community/openjiuwen/examples/refund_consult_pair.mjs --statements $py $base.folder $base.report_sha256 $out guarded --json | ConvertFrom-Json
if ($LASTEXITCODE -notin 0,2 -or !$graded.graded) { throw '逐题接收未完成，保留输入和原目录' }
$graded.streamed_this_command
$graded.check
```

自行接入时，宿主运行 `desk-reply --attach BASE BASE_SHA --stdio`，只在标准输出逐行发送 `{prompt, prompt_sha256}`。每行回送 `{reply, reply_sha256}` 到宿主标准输入。两个内部对象分别取下文的一道题和该题的一条答复。指纹按各自对象的规范 JSON 字节计算。回件每行含换行最多 4,096 字节，整轮最多 84 题。宿主的结果和错误走标准错误。错引已见步骤可以评分，跨题、超前引用和缺答会中止。整轮最后统一评分。收到提问流结束信号后，答题方也要关闭输出。最后多回一行或一个字节，都不能生成答复报告。只有调查复测支持[另存断线交接](REFUND_RESCUE.md)。

该协议只控制宿主发出的内容。持续运行的程序可能记住之前的题。要隔离一道题，请另出单题并使用干净的答题环境。只运行自己信任的本机代码，不授予答题方私有文件访问权。

**整份交卷。** 需要比较两套程序时，可将逐题收答得到的 `answers-1.json` 连同其答卷指纹作为同一份原题的 `--answers` 输入。即使题面相同，不同轮次、不同程序路径和接手者的卷也不能互换。

答题方只拿匿名的 `questions.json` 和分开传递的题单 SHA-256。把独立示例单独放在答题目录即可。将 `respond` 的第三个参数换成自己的函数，每题只返回准备陈述的内容和所引步骤。文件使用按键名排序的紧凑 UTF-8 JSON，无 BOM 或末尾换行，每份最多 65,536 字节。

- 题单 `runproof-refund-statements/v1` 每题给一个临时标记、金额（分）、开始时已有的原件种类、未匹配件数，以及截至该步的事件。每条最多 7 步。
- 答卷 `runproof-refund-statements-answers/v1` 包含 `schema`、`questions_sha256` 和依原顺序填写的 `answers`。每题包含 `question_sha256` 和 `claims`。每句形如 `{"claim":"receipt","step":2}`。没有引用用 `null`，整题沉默用空数组。不能省题、换序、引用未来步骤或重复同一种说法。
- 六种说法分别是入账 `posted`、回滚 `rolled_back`、一张匹配回执 `receipt`、已到账 `settled`、未到账 `not_settled`、获准重试 `retry`。一句即使属实，也要引对步骤。遗漏按可确认的事实计，沉默本身不能证明查明了结果。自由文本、身份和实际对客发送均不在核验范围内。

## 换人复核

复核人从另一条可信渠道取报告指纹，使用生成时的可信源码。保留完整目录和新旧指纹。程序路径的目录还包含 `coach.json` 和 `review/`、`a/`、`b/`，请一起保留。下列核对会重算原始交接、步骤、题单、收到的答卷、结论和页面，不再联系答题方或运行 SDK。只有网页时无法独立复核。指纹相符不能证明身份或材料交齐。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --check .local/received REPORT_SHA
```

`0` 表示完成且未标出待办，`2` 表示完成但答卷、原调查或整场复测还有待复核事项。核对空白练习时 `graded` 为假。即使两份答卷都没错，原调查也可能仍在等材料。`3` 表示中断或拒收，保留原件，先核对提示的输入、题号或步骤。新输出须另选位置，不能覆盖原目录。

想知道为什么第一步必须保留判断，用完整交接运行 `desk-study FILE SHA --statements`。[同一题面的三种结局](STAGE_CLOSEOUT.md#同一笔退款能说到哪一步)可以从原案复算，不必再创建退款练习。

## English

Close the answer stream when the host finishes asking. Trailing bytes prevent publication. For an interrupted investigation, keep the [private handover](REFUND_RESCUE.md#english).

**Compare what each person could say.** Replace `REVIEW_SHA` with the separately saved digest of the reviewer's report. Each command uses the same reviewed handover and saves a separate private folder. Both exit **2** because the program's unanswered turn stays open.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --rescue .local/review-01 REVIEW_SHA --out .local/program-01 --en
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --rescue .local/review-01 REVIEW_SHA --reviewer --out .local/reviewer-01 --en
```

In record 04 the program found zero receipts at step 3. The reviewer checked the transaction at step 4. Only at step 5 can the reviewer report the rollback. Follow the draft citations back to the reads. Follow **See missing reply** to 03. The file delivered in 04 leaves the original gap in 03 open. Records 01 and 07 are copies. The program has seven questions across all records, the reviewer has two. To ask only about step 4, add `--at 4 4` to the reviewer command and use a new folder. Drafts stay private. No message or refund is sent.

**A merchant posting does not prove customer settlement.** In the live desk choose **Check a customer reply**. For a separate exercise run `python -E -S -B -X utf8 -m demo.refund_walk desk-reply --new --en` from trusted source. This creates three synthetic requests. In record 01 the receipt appears at step 2 and the verified posting at step 3. Neither proves the customer received the money. Use **Try a reply** to change a citation and follow it to **Sources**.

For an existing case use `--example-case DIR SHA`, for a full handoff use `--entry FILE SHA`, or reuse a checked `--review DIR SHA` or `--lab DIR SHA`. Add `--at 1 2` to isolate the second step of the first handoff. A complete handout may contain later steps. Send only the public questions and a separately trusted digest to the participant.

**When the program reads the receipt first**, cite step 1. Step 2 now checks transaction state. In **Review path** choose **3 · Receipts first** to see the old citation point to the wrong read. For an existing [full replay](REFUND_COACH.md#english), select a program by its number in that folder. Add `--reviewer` to ask only about steps after handover. Earlier material remains available for citations. Blocked proposals and missing observations do not become questions. Later files stay in their own records.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --coach .local/replay COACH_SHA --program 3 --out .local/base --en
node community/openjiuwen/examples/refund_consult_pair.mjs --statements PYTHON .local/base BASE_SHA .local/graded guarded --en
```

Use an absolute path to a trusted Python executable. `BASE_SHA` is the unanswered report digest. The host sends one public question at a time via `desk-reply --attach BASE BASE_SHA --stdio`. Each JSON line wraps a single question in `{prompt, prompt_sha256}` or its answer in `{reply, reply_sha256}`. Reply lines are limited to 4,096 bytes including the newline. The host checks each question digest and citation range before continuing. Final results go to standard error. A process can retain prior questions. For a clean one-question trial use `--at SLOT STEP` with a fresh participant. Run trusted code only.

For a whole handout use Node.js 24 with the public file and its own digest.

```sh
node community/openjiuwen/examples/refund_reply.mjs questions.json QUESTIONS_SHA before.json hasty
node community/openjiuwen/examples/refund_reply.mjs questions.json QUESTIONS_SHA after.json guarded
```

Keep the host's original folder intact. Place the two returned files under `.local`. Use their respective independent digests. The first rule makes deliberate mistakes. Substitute `silent` to check omissions. The offline Python participant uses `integrations.openjiuwen.answer_trial` with `--statements`.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --attach .local/base BASE_SHA --answers .local/before.json BEFORE_SHA --answers .local/after.json AFTER_SHA --en
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --check .local/received REPORT_SHA --en
```

Check the complete returned folder with trusted matching source and an independent report digest before opening the page. Exit 2 means the check completed with findings or outstanding work in the original investigation. Exit 0 means no pending items were flagged. Check `graded` in JSON to see if submissions were present. Exit 3 means stop and inspect. These fixed statements provide no proof of authorship, settlement, retry permission or messages sent.
