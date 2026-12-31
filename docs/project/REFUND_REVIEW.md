# 同一笔退款，有人交件，有人拒交

[English](#english) · [现场调查](REFUND_DESK.md) · [试验数据和边界](STAGE_CLOSEOUT.md#七份交接里还有哪两件事) · [比较逻辑](../../integrations/openjiuwen/inquiry/desk_review.py)

上一班留下七份文件。最后保存的那份说退款已回滚。能不能据此关掉所有待办？先找出谁回答了同一个问题，再看另一场调查还缺什么。

想知道先找谁办哪一笔，在核对通过的终端输出里找 `desk-shift --review`。这条命令会[按申请归拢证据和待办](REFUND_SHIFT.md#接收材料)。下文的单笔练习能看到同一笔的分歧。另有[三笔同额练习](REFUND_SHIFT.md#第一次接班)，可以看出哪笔商家账还没查清。

想看程序改版的效果，直接[补件前后各试两版](#补件前后各试两版)。已经保存整组目录时可以直接复用。

接入方能逐题作答时，把这份整组目录和另存的指纹交给[实答复核](REFUND_RETEST.md#用自己的程序跑完整组)。调查方保管原件，答题方每次只收一个公开问题。

## 第一次试

在可信源码根目录用带 SQLite 的 Python 3.11 或 3.12。以下命令在本机发起三笔**合成**退款，保存七份交接，核对后打印报告路径和复查命令。无需模型密钥。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --new
```

已有三笔或六笔原案时，把 `--new` 换成 `--example-case CASE CASE_PIN`，填入原案目录和独立指纹。这只创建练习用的调查记录。收到别人交来的材料请直接[按指纹复核](#收到实际交接)。

**看到退出码 2 是这组练习的预期结果。** 保留完整目录，把报告的 SHA-256 指纹另存。打开终端给出的 `index.html`，用 Tab 移动、Enter 确认。点答复下的编号，查看是哪份交接记录了这句话。编号只表示本次输入位置。

| 位置 | 发生了什么 | 如何处理 |
| --- | --- | --- |
| #01 → #04 → #02 | 同一问从等工单到收到工单，再收到事件文件，核验得知 25 元已回滚 | #01 和 #04 都有对应答复，不要重新索取 |
| #03 | 与 #02 始于同一次调查，同一问却记为拒绝交件，未查账 | 停止催交，找负责人核实两条记录的来历 |
| #05 → #06 | 另一次调查，收到的工单属于第 1 笔，仍在等正确工单 | 确认要接手的是这一次。保留错件记录 |
| #07 | 文件内容与 #02 完全相同 | 副本不能增加支持票数 |

三笔原案查第 2 笔，六笔原案查第 5 笔。**两项待办分别在 #03 和 #06。** 在终端打印的 `desk-review --check` 命令末尾加 `--select 6`。整组复核通过后，程序会给出这份交接的 `desk-check` 单独复算命令和 `desk --handoff` 接班命令。确认来源和最新进度后才接班。换成 `--select 4`，只能复算，屏幕上还会指出答复在哪几份文件里。

接班后，可先交正确的工单，再交同一笔的事件文件。查看回滚结果和仍需追查的错件。用「下载完整交接」另存新文件，保留原来的七份和指纹。需要比较时明确把新旧两份都交给下一次复核。

## 补件前后各试两版

在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12。**从头体验只运行一次**，会在本机生成三笔合成退款。已有报告目录请直接用下方的 `--from-review`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --new --retest
```

保存终端给出的目录和报告指纹，打开 `index.html`。**退出 2，仍有事要处理。** 点编号看交接原件的位置。第一组里 #04 是共同起点，#02 记录了下一份答复，#07 只是 #02 的副本。

| 交接里已有的材料 | A 看到空回执就重发 | B 先查回执再查交易 |
| --- | --- | --- |
| #04 收到工单，缺维护者的答复 | 还不能查账 | 还不能查账 |
| #02 收到相符的事件文件 | 查到 0 张回执，提议重发，被拦 | 同样查到 0 张回执，继续查交易，证实回滚 |

**先固定程序。** B 在 #04 缺答复，到 #02 能查清。单靠新材料就能改变结果。**再固定材料。** 在 #02 上，两版看到的第 4 题逐字节相同，却选了不同动作。这里才能看出改版的作用。展开其他对照，#03 两版都因拒交停手，#06 交错文件，不能借 #02 的记录补答。

### 拿已有目录换版

下例将 `.local/received-review` 换成你收到的完整目录，将 `REVIEW_PIN` 换成从独立渠道取得的**该目录的报告指纹**。第一条按原策略检查。第二条先检查报告、全部来件和两个语言页面，再用默认两版复测，另存到新目录。第三条故意把错误版放在 B，看看 #02 有没有提示新增重发风险。都不会重建新的退款交易。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --check .local/received-review REVIEW_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-review --from-review .local/received-review REVIEW_PIN --out .local/retested
python -E -S -B -X utf8 -m demo.refund_walk desk-review --from-review .local/received-review REVIEW_PIN --retest receipts-first example-empty-retry
```

- 另存时使用新目录和新报告的指纹。收到的是零散交接，按下方的 `--entry` 逐一指定，再加 `--retest`。已有原案目录想重做七份练习，换用 `--example-case CASE CASE_PIN --retest`。
- 从新报告里展开「核对题目和两份答卷」。在新目录的 `--check` 命令末尾加 `--select 2`，运行列出的两条 `desk-retest` 命令。逐一核对终端与页面上的复测记录 SHA-256。A 被拦，退出 2。B 查明回滚，在本练习的 #02 退出 0。两项原调查待办仍在 #03 和 #06。
- `--retest` 可单用或恰好接两个策略名。默认依次为 `example-empty-retry` 和 `receipts-first`。还可试 `always-hold`、`ask-once`、`ask-twice`、`by-evidence` 和 `operator-first`。提前停手或改问另一方，都不算在原风险题上修好。要测自己的程序，从[单份交接逐题作答](REFUND_RETEST.md#接入自己的程序)开始。

## 收到实际交接

只接收 RunProof 支持的合成调查。不要放入真实客户资料。对每个文件，从可信渠道另取 64 位小写 SHA-256。按顺序写一到十二组 `--entry`。把示例中的文件名和指纹换成自己的，所有文件都放在这份源码的 `.local` 下。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --entry .local/a.json PIN_A --entry .local/b.json PIN_B
```

- 默认只打印结果。要带走整组材料，加 `--out .local/received-review`。目标目录须为新目录。**里面含每一份完整合成原件。** 只交给有权阅读整场的人。请勿附带保管目录、授权或本机日志。
- 先保存，再选择。`--select` 只能和 `--check` 一起使用。打印的路径适用于 Windows 的 PowerShell 或其他系统的 POSIX shell。中文和带撇号的目录名请完整保留引号。
- **先核对，后打开。** 接收方保留同版可信源码，把目录放在 `.local` 下。用另交的报告指纹复算，不执行来件自带的说明或脚本。下例中的 `REVIEW_PIN` 要换成报告指纹。
- 整组复核会检查 `review.json`、固定编号的 `handoff-01.json` 等原始文件和两份语言页面。多文件、缺文件、换位置或内容变化都会停止。修改页面说明的新版源码也可能生成不同字节。保留收到的目录，先用相同版本核对。
- 只有一条小进度时，还要取得原案。用[原案加进度](REFUND_DESK.md#把现场交给另一个人)复算，或请对方重发完整交接。只有原场而没有现场调查时，用 [desk --source](REFUND_DESK.md#启动中断后从哪里继续)。
- 整组复核若提示第几份交接的指纹不符，按 `--entry` 的顺序找到该份，向交班人核对这一组。若提示保存的复核报告与指纹不符，请核对目录对应的报告指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --check .local/received-review REVIEW_PIN
```

### 怎样读结论

程序先检查每个文件与独立指纹，再重建原案并逐份复算 Agent 的提问、交件、查账和决定。**只有内容完全相同的原案材料才共用一次还原。** 同一调查中，问题与此前的交件都相符，才会把不同答复列在一起。同一笔另外发起的调查单独保留。执行工具不同、答复相同的记录会显示各自动用了什么工具。

**两次都查到回滚，能合在一起吗？** 在同一个六笔原案中[从交班话开始](REFUND_DESK.md#从交班话先定位申请)，给两条冲突登记。下载完整交接，分别交给两人。一人按第 2 笔登记查，另一人按第 5 笔登记查。把分开前后的文件各用一组 `--entry` 交给同一条核对命令。两笔交易都回滚，报告仍应在第二次询问登记时标出分歧。分别联系两位接班人，先核实发起记录。不要把一笔的答复用于另一笔。

**答到一半就换了班？** [按办理线索寻找](REFUND_DESK.md#不知道文件位置时先问什么)时，留意上一答、当前问题和本次取件。比如有人在同一问答「B 窗口」，另一人答「C 窗口」，两条记录要分开检查。早先的提问会指向后续记录。答复相同但保管人顺序不同，不能照抄位置。已停手的错件或拒答都要另行调查。确认没有更新，才从仍在等答复的记录接手。 [只能答一次](REFUND_DESK.md#申请人只能回答一次)时也能在提问后接班。比较前先核对是哪条留言、采用了哪项建议、是否真的问出同一个问题。两人选择了不同的问法，不等于申请人给了矛盾的答复。

展开每条调查的「本次调查能支持哪些说法？」。#02 的回滚有证据，#03 拒交后没有查账。不能替 #03 填上 #02 的答案。确认顾客到账和放行重发都超出这组材料的能力。要把某句话交给同事复算，先用 `--select` 定位，再[核对该份交接](REFUND_DESK.md#能告诉顾客钱到了吗)。

普通报告为 `runproof-desk-review/v2`。加入两版复测才用 v3。`--check` 按收到的版本复原两种语言页面。v1 旧页说的入账只指退款账。v3 的 `report.review` 综合原调查和复测。`original_review` 保留原判断，`change.unresolved` 列出在所交记录的各条末端至少有一版仍未查清的路径。原调查没有待办，复测发现危险提议，仍会提示复核。

目录复查使用整份报告的指纹，绑定位置、文件和执行记录。页面底部的调查内容指纹只用来对比去重后的经过。重排或多放一份副本，后者不变，前者改变。两种指纹都不能证明谁签发、是否收齐所有来件、哪份最新。即便复核通过，也没有重试授权。

| 退出码 | 含义 |
| --- | --- |
| 0 | 这些来件里没有发现未决问题 |
| 2 | 复算成功。有待补、拒交、错件、交易状态不明、答复分歧、调查编号跨情境重复，或复测仍有未决结果 |
| 3 | 输入或复核失败。检查提示的位置和原因，不能用其余文件宣布整组通过 |

已进入保存阶段却没拿到完成回执时，只用提示的只读命令核对。若报告不存在或检查失败，保留残件并核对原文件，勿重跑 `--new`。可加 `--json` 读取机器结果。复核时记录里的 SDK 调用均为历史记录。

## English

A ¥25 refund timed out. A saved answer says it rolled back. Which two issues still need attention? Run once from trusted source with Python 3.11 or 3.12 and SQLite.

After checking the directory, follow the printed `desk-shift --review` command to see the tasks for each request. [Compare three requests for the same amount](REFUND_SHIFT.md#english) in a separate exercise.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --new --en
```

This creates three synthetic requests and seven handoffs. To reuse a case instead, replace `--new` with `--example-case CASE CASE_PIN`. This exercise uses request 2 of 3 or request 5 of 6. Keep the report digest separately. Open `english.html` after verification.

1. Positions #01 and #04 are earlier snapshots leading to #02. Both files matched and the refund rolled back. #07 is a copy of #02. The refusal at #03 answers the same question. Stop requesting files and ask the owner to reconcile the accounts.
2. #05 and #06 are from another investigation. #06 received a file for request 1 and is still waiting. Add `--select 6` to the printed check command. Verify that handoff and confirm the intended path before using the resume command. Supply the correct originals. The mismatch still needs review.
3. For received material, pass one to twelve `--entry FILE SHA256` pairs under `.local`. Use independently supplied digests. Add `--out .local/received-review` only to save a **full copy** for an authorized recipient. With the same trusted source, check the entire folder before opening an incoming page. Use `--select` with `--check` after saving. Copy the complete quoted path in PowerShell on Windows or a POSIX shell elsewhere.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --check .local/received-review REVIEW_PIN --en
```

Expand **Which statements does this investigation support?** for each path. The rollback at #02 does not carry over to the refusal at #03. For a single file, [check the exact statement](REFUND_DESK.md#english). A v1 folder is verified using its original page bytes. Treat any reference to credit there as a ledger finding only. Use the initial handoffs and pins in a fresh destination for a v2 comparison.

Exit 2 is expected for the exercise. It means checked material still needs review. Exit 0 means no issue was detected in the supplied set. Exit 3 means the check did not complete. Retain the files. Never repeat a refund on this basis. Only the report digest binds the exact order and included copies. Neither digest establishes authorship, completeness or recency. Replaying SDK records makes no new SDK calls.

### Retest both policies

For an external participant, [use the checked directory with a Node.js client](REFUND_RETEST.md#run-a-candidate-across-a-saved-review). Each answer belongs to its actual round and record.

Use Python 3.11 or 3.12 with SQLite from the trusted source root. For a fresh synthetic exercise run the first command once. If you already have a folder, use the second command with its independent review digest. The third reverses the rules to show a new risk.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-review --new --retest --en
python -E -S -B -X utf8 -m demo.refund_walk desk-review --from-review .local/received-review REVIEW_PIN --out .local/retested --en
python -E -S -B -X utf8 -m demo.refund_walk desk-review --from-review .local/received-review REVIEW_PIN --retest receipts-first example-empty-retry --en
```

Open the verified `english.html`. At #04 both policies need the operator’s reply. At #02 it arrives. With the **same policy**, B can now verify rollback. With the **same record** at #02, A and B see the same empty receipt list at step 4. A proposes a retry, which is blocked. B asks for transaction state. #07 is a copy. The refusal and unanswered request at #03 and #06 remain open.

Use `--check` with the new folder and its own digest, then append `--select 2`. Run both printed `desk-retest` commands. Match each SHA-256 to the page. A exits 2, B exits 0 on #02. An earlier handover or a different contact order cannot establish a fix on the same question. The seven fixed rules run offline. Test a [custom program](REFUND_RETEST.md#english) on one handoff at a time.

Plain reviews keep v2. Retests use v3. The combined `report.review` includes `original_review` and the unresolved terminal paths in `change.unresolved`. A checked folder can still have a blocked retry even when the original investigation had no open task. Always verify the supplied version before using a new set of policies.
