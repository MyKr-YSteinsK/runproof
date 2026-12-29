# 同一笔退款，有人交件，有人拒交

[English](#english) · [现场调查](REFUND_DESK.md) · [试验数据和边界](STAGE_CLOSEOUT.md#七份交接里还有哪两件事) · [比较逻辑](../../integrations/openjiuwen/inquiry/desk_review.py)

上一班留下七份文件。最后保存的那份说退款已回滚。能不能据此关掉所有待办？先找出谁回答了同一个问题，再看另一场调查还缺什么。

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

新版报告为 `runproof-desk-review/v2`。复核已保存的 v1 时，程序按旧版原字节检查两种语言的页面并提示旧措辞的局限。旧页说的入账只指退款账。要看新判断，请将原始交接和各自的独立指纹交给 `--entry`，另存到新目录。

目录复查使用整份报告的指纹，绑定位置、文件和执行记录。页面底部的调查内容指纹只用来对比去重后的经过。重排或多放一份副本，后者不变，前者改变。两种指纹都不能证明谁签发、是否收齐所有来件、哪份最新。即便复核通过，也没有重试授权。

| 退出码 | 含义 |
| --- | --- |
| 0 | 这些来件里没有发现未决问题 |
| 2 | 复算成功。有待补、拒交、错件、交易状态不明、答复分歧或调查编号跨情境重复 |
| 3 | 输入或复核失败。检查提示的位置和原因，不能用其余文件宣布整组通过 |

已进入保存阶段却没拿到完成回执时，只用提示的只读命令核对。若报告不存在或检查失败，保留残件并核对原文件，勿重跑 `--new`。可加 `--json` 读取机器结果。复核时记录里的 SDK 调用均为历史记录。

## English

A ¥25 refund timed out. A saved answer says it rolled back. Which two issues still need attention? Run once from trusted source with Python 3.11 or 3.12 and SQLite.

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
