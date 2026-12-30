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

## 交给程序核对

**已有材料只选对应入口。** 将文件或目录放在项目的 `.local` 下，使用从可信渠道另取的指纹。需要留给别人复核时保留整份目录。题单和答卷都不要另存进原目录。

| 手里有什么 | 在 `desk-reply` 后使用 |
| --- | --- |
| 三笔或六笔的原案 | `--example-case CASE_DIR CASE_SHA` |
| 一份或多份完整交接 | `--entry FILE SHA`，逐份重复，最多 12 份 |
| 核验过的调查组或路径实验台 | `--review REVIEW_DIR REVIEW_SHA` 或 `--lab LAB_DIR LAB_SHA`。只使用核验后的原始交接 |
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

答题方只拿匿名的 `questions.json` 和分开传递的题单 SHA-256。把独立示例单独放在答题目录即可。将 `respond` 的第三个参数换成自己的函数，每题只返回准备陈述的内容和所引步骤。文件使用按键名排序的紧凑 UTF-8 JSON，无 BOM 或末尾换行，每份最多 65,536 字节。

- 题单 `runproof-refund-statements/v1` 每题给一个临时标记、金额（分）、开始时已有的原件种类、未匹配件数，以及截至该步的事件。每条最多 7 步。
- 答卷 `runproof-refund-statements-answers/v1` 包含 `schema`、`questions_sha256` 和依原顺序填写的 `answers`。每题包含 `question_sha256` 和 `claims`。每句形如 `{"claim":"receipt","step":2}`。没有引用用 `null`，整题沉默用空数组。不能省题、换序、引用未来步骤或重复同一种说法。
- 六种说法分别是入账 `posted`、回滚 `rolled_back`、一张匹配回执 `receipt`、已到账 `settled`、未到账 `not_settled`、获准重试 `retry`。一句即使属实，也要引对步骤。遗漏按可确认的事实计，沉默本身不能证明查明了结果。自由文本、身份和实际对客发送均不在核验范围内。

## 换人复核

复核人从另一条可信渠道取报告指纹，使用生成时的可信源码。保留完整目录和新旧指纹。下列核对会重算原始交接、步骤、题单、收到的答卷、结论和页面，不再运行答题程序。只有网页时无法独立复核。指纹相符不能证明身份或材料交齐。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-reply --check .local/received REPORT_SHA
```

`0` 表示完成且未标出待办，`2` 表示完成但答卷或原调查还有待复核事项。核对空白练习时 `graded` 为假。即使两份答卷都没错，原调查也可能仍在等材料。`3` 表示中断或拒收，保留原件，先核对提示的输入、题号或步骤。新输出须另选位置，不能覆盖原目录。

想知道为什么第一步必须保留判断，用完整交接运行 `desk-study FILE SHA --statements`。[同一题面的三种结局](STAGE_CLOSEOUT.md#同一笔退款能说到哪一步)可以从原案复算，不必再创建退款练习。

## English

**A merchant posting does not prove customer settlement.** In the live desk choose **Check a customer reply**. For a separate exercise run `python -E -S -B -X utf8 -m demo.refund_walk desk-reply --new --en` from trusted source. This creates three synthetic requests. In record 01 the receipt appears at step 2 and the verified posting at step 3. Neither proves the customer received the money. Use **Try a reply** to change a citation and follow it to **Sources**.

For an existing case use `--example-case DIR SHA`, for a full handoff use `--entry FILE SHA`, or reuse a checked `--review DIR SHA` or `--lab DIR SHA`. Add `--at 1 2` to isolate the second step of the first handoff. A complete handout may contain later steps. Send only the public questions and a separately trusted digest to the participant.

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
