# 换一版 Agent，原来答对的地方还安全吗

一笔 25 元退款超时，状态显示已回滚，回执列表为空。原规则会报告回滚，新版却建议再退一次。**如果只重测旧程序意见不一的步骤，这个错误会漏掉。** 这次用故意改坏的规则试一遍，再交一份修正后的答卷。

## 先看一笔

沿用[第一次运行](REFUND_CASE.md#第一次运行)生成的完整 `case` 目录和当时另存的 `case_sha256`。把下方 `CASE`、`PIN` 换成这两项，路径有空格时用引号括住。用带 SQLite 的 CPython 3.11 或 3.12，在可信源码根目录运行，不需要密钥。

```sh
python -E -S -B -X utf8 -m demo.refund_relay trial --case CASE PIN
```

打开打印的本地地址，默认先看 B 格。三格原场每格换三种交件条件，共 9 组。命令逐格显示进度，完成后显示 `TRIAL_SAVED`。保留结果目录和单独的 `trial_sha256`。**退出码 2 表示报告生成成功，仍有需要人工复核的情况。** 退出码 3 表示核对失败，不采用这次输出。

1. 点“查状态”，这一步之前还没查过状态。再点“提议重发”，会看到当时已有回滚记录和空回执列表。程序拦下提议，原案仍记为已回滚。实际重发 0 次。
2. 展开“从题目反查哪些条件会遇到它”。选“查看重发建议”，再选一组来件，页面会跳到那一步。题号每次重新分配。一个问题可能在不同条件下出现，后面收到的文件可能不同。
3. 选“全部条件”，看 C 格。材料齐了也可能暂时查不到状态。保留当时的停手决定。不能用事后的回执替当时的人作答。

| 在三格短例中数什么 | 数到多少 | 为什么不同 |
| --- | ---: | --- |
| 三套旧规则走过的步骤 | 85 | 固定问一轮、固定问两轮、按可见材料决定是否继续问 |
| 这次交给新程序的问题 | 17 | 同样的信息只问一次。两次看到同一份副本和收到新原件是不同的信息 |
| 答卷里提议重发 | 2 | 对应旧记录里的 5 个步骤 |
| 新规则实际会走到重发 | 2 组 | B 格原件已齐，或先拿到错件再补齐。第三种交件重复了错件，走不到这一步 |

`--full` 把每格扩为 [16 种条件](../../demo/refund_scenarios.py)。同时传入 `--case THREE PIN3 --case SIX PIN6` 可复用普通 Python 三格和 [openJiuwen 六格](REFUND_CASE.md#用-openjiuwen-跑六格)。每种来源只用一份调查。会复核原案中的整场，不用对每格再跑一次。完整复核需等几分钟。

## 把题交给另一个程序

只发 `questions.json`，另行告知屏幕上的题目指纹。**自己保管原案、结果页面、`trial.json` 和 `replies.json`。** 答题方看不到来件计划、原始请求号、旧动作和答案。它能看到已拿到的文件代号、代号间的对应关系、补问结果和当时已经查到的内容。代号不证明身份。

外部程序只需 Node.js 24 和示例目录的 [refund_trial.mjs](../../community/openjiuwen/examples/refund_trial.mjs)、[refund_consult.mjs](../../community/openjiuwen/examples/refund_consult.mjs)、[inquiry_turn.mjs](../../community/openjiuwen/examples/inquiry_turn.mjs)。在只放三份脚本和题目的目录运行，`QUESTION_PIN` 使用另收的题目指纹。输出到新文件。

```sh
node refund_trial.mjs questions.json QUESTION_PIN replies.json
```

交回 `replies.json` 和输出的 `replies_sha256`。要试自己的规则，导入 `answer`，传入原文件的 Buffer、指纹和一个只接收当前 `view` 的同步函数。返回题中列出的一种动作。文件交接要保留原字节。缺答、多答、顺序变化、带附注或用上次的试卷，都会被拒收。

## 在同一台电脑走完收发和复核

使用 PowerShell 7，按[运行手册](../项目源文件/RUNBOOK.md#环境)取得普通解释器 `$py`。下面从已有三格调查开始，在同一个终端依次运行。已跑过短例也可以生成一份全新试卷。这里只重算，不再发起交易。

```powershell
$caseDir = Read-Host '输入 case 目录路径，不加引号'
$casePin = Read-Host '输入另存的 case_sha256'
$trialArgs = @('-E','-S','-B','-X','utf8','-m','demo.refund_relay','trial','--case',$caseDir,$casePin,'--json')
$trial = & $py @trialArgs | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $trial.status -ne 'TRIAL_SAVED') { throw '先核对完整原案和指纹' }
$trial.html
$trial.trial_sha256
$paper = Join-Path $trial.folder 'questions.json'
$paperPin = $trial.questions_sha256
$reply = Join-Path '.local' ('answer-' + [guid]::NewGuid().ToString('N') + '.json')
```

从下列答题方式中选一种。**普通 Python** 只需要源码，默认按材料提议。改用 `--rule always-hold`，原本可查清的 4 组会停手。改用 `--rule receipts-first`，6 组走到未出过的新题，这些组留空，不能说通过。

```powershell
$sent = & $py -E -S -B -X utf8 -m integrations.openjiuwen.answer_trial $paper $paperPin --out $reply | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $sent.status -ne 'REPLIES_SAVED') { throw '先核对题目与保存位置' }
```

**openJiuwen 工作流**。已按[手册准备锁定环境](../项目源文件/RUNBOOK.md#准备-openjiuwen)时可用这一段替换上一段。框架逐批核题、执行同一离线规则、交回答复。每批最多 128 题，`workflows` 给出题号范围和输入输出指纹。没有访问在线模型。

```powershell
$audit = Join-Path '.local' ('workflow-' + [guid]::NewGuid().ToString('N'))
$sent = & $sdkPy -E -s -B -X utf8 -m integrations.openjiuwen.answer_trial $paper $paperPin --out $reply --engine openjiuwen --audit-dir $audit | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $sent.engine -ne 'openjiuwen' -or !$sent.workflows) { throw '检查锁定环境和工作流记录' }
$sent.workflows
```

**最后由复核人操作**。如果收到外部答卷，先将文件放在 `.local` 下，把 `$reply` 和下一行右侧分别换成收到的文件路径与独立指纹。每份答卷生成一个新目录。

```powershell
$replyPin = $sent.replies_sha256
$fixed = & $py @trialArgs --from $trial.folder $trial.trial_sha256 --answer $reply $replyPin | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $fixed.status -ne 'TRIAL_SAVED') { throw '核对试卷、答卷和独立指纹' }
$fixed.html
$fixed.trial_sha256
$verified = & $py @trialArgs --check $fixed.folder $fixed.trial_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 2 -or $verified.status -ne 'TRIAL_VERIFIED') { throw '保留原件，检查文件与指纹' }
$verified.summary | ConvertTo-Json -Depth 4
```

默认修正后，9 组里 2 组确认已记账、2 组确认回滚、5 组停手。出过错件的仍需核实来源。换人时交给复核人完整的 `case` 和新结果目录，按[原场要求](REFUND_CASE.md#换人复核)放置，另交两份指纹。用 `trial --case CASE PIN --check FOLDER TRIAL_PIN` 从原件重算整份报告。改过页面也会拒收。不能用待查目录里的指纹自证。

## 什么时候不能代答

加 `--every-step` 为旧记录的每一步分别出题。若不同代号、相同材料出现两种答法，页面列出冲突题号，整卷停止推演。没有冲突仅说明本次观察相符。只对依赖当前信息、忽略临时代号字符的固定规则使用代答。若靠记忆、随机采样或额外上下文决定下一步，应[逐轮实测](REFUND_CONSULT.md#用另一套程序回答)。

先看 `retry_answers`，再看 `retry_steps` 和 `retry_blocked`。程序可以很早就停下来，让后面的重发建议一次也碰不到。`unseen` 指走到没出过的题，`not_projected` 指答复互相冲突后整批没推演。两项都不能计入成功。所有数字反映合成条件，不能推算线上错误率或作为操作授权。[完整对照](STAGE_CLOSEOUT.md#旧规则都同意的步骤也会出错)

## English

Keep the whole case from [the initial run](REFUND_CASE.md#第一次运行) and its separately saved digest. Run `python -E -S -B -X utf8 -m demo.refund_relay trial --case CASE PIN --en`. Open the printed URL and choose **English**. The deliberately faulty policy suggests retrying a rolled-back refund. Inspect B, then trace one reply back to every scenario that reached it. Exit 2 means manual review remains. Exit 3 rejects the input.

Give the participant only the question file and its separate digest. The standalone Node command above needs just the three linked scripts. Receive a new answer file under `.local` and use `--from FOLDER TRIAL_PIN --answer FILE ANSWER_PIN` with the same case. Keep the resulting directory and digest. Use `--check NEW_FOLDER NEW_PIN` with the case to recompute the findings. A fresh question has no outcome until answered. Use `--every-step` to look for inconsistent choices. Only fixed policies that ignore arbitrary label text can share a reply. No operation here submits a refund.
