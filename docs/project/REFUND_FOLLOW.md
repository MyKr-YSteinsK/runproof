# 商家已入账，原来的问题也答了吗

[English](#english) · [先合并两份进度](REFUND_JOIN.md) · [完整交接怎么来](REFUND_DESK.md#把现场交给另一个人) · [运行环境](../项目源文件/RUNBOOK.md#环境)

接班人手里有一份合并目录。申请 01 已经有工单，第 2 步在等事件文件。后来，有人交来一份完整调查。**先看商家账变了多少，再看这份调查是否答了当初那一问。** 另开调查也能查到同一笔入账。

## 接收已有交接

在生成报告的同版可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12。目录放在 `.local/` 下。Windows 可把 `python` 换成手册中的 `& $py`。以下大写参数均须换成实际值。

1. 保留完整合并目录或上一次续查目录。从可信渠道取得这份目录的报告指纹 `REVIEW_PIN`。以 `.local/team-review` 为例，先复算，再打开随附的网页。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/team-review REVIEW_PIN
```

2. 只接收已经拿到的**完整交接** `LATE.json` 和单独保留的交接文件指纹 `LATE_PIN`。完整交接含整场合成原件和一轮进度。只有调查记录、事件文件或保管记录时，先向交件人核对材料。把本次结果放进新目录。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --next .local/team-review REVIEW_PIN --received LATE.json LATE_PIN --out .local/later
```

3. 另存终端最后一条 `--check` 命令里的新报告指纹 `LATER_PIN`。打开自己生成的 `.local/later/index.html`。用上下键切换收件，Home 和 End 跳到首尾。上方建议和下方待办始终属于当前报告。中间显示**当时**的申请、所查步骤、答复和建议变化。带 `#` 的是文件编号，多次收到同一份文件仍沿用原编号。

4. 交班时只把完整的 `.local/later/` 交给获准查看整场原件的人，通过可信渠道另传 `LATER_PIN`。对方可在同版源码的另一目录复核。再次收件时从这一次的结果继续。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/later LATER_PIN
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --next .local/later LATER_PIN --received SECOND.json SECOND_PIN --out .local/later-2
```

每次只收一份，最多 12 次，重复提交也占一次收件。初次合并保存在 `before/`，新交接按首次收到的顺序存为 `handoff-NN.json`。原清单、合并时的每份报告、当时的建议和各次收件前的报告指纹都能重建。无法据此判定哪份材料在现实中更新、签发人是谁或材料是否齐全。

## 在同一笔上试四种答复

沿用[两位同事的三笔练习](REFUND_JOIN.md#在同一批合成材料上试一次)，保留合并目录和指纹。先运行合并报告输出的 `desk-check` 复查建议所指的完整交接。核实申请 01、事件文件维护者、第 2 步。编号由材料决定，别照抄别人的编号。要在调查台继续练习，使用同一文件及指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --handoff FILE FILE_PIN
```

每次从这份进度单独接手，在调查台[下载完整交接](REFUND_DESK.md#把现场交给另一个人)，另存文件指纹。每种情况都从原合并目录开始，用上面的 `--received` 命令，换一个新输出目录。

| 在练习里怎么选 | 能核实的商家结果 | 原来的第 2 步 |
| --- | --- | --- |
| 交申请 01 的事件文件 | 第 3 步查到增加 25 元，第 4 步有一张回执，第 5 步确认入账 | 交件相符 |
| 保管人拒交 | 未查清，转人工 | 已答复，明确拒交 |
| 先交申请 02 的事件文件，再补交申请 01 的 | 能确认入账，早先的错件仍须追查 | 第 2 步交错，第 3 步才补对。可在纠正前后各保存一次。 |
| 第 2、3 步两次都交申请 02 的事件文件 | 仍缺原件，不能查账 | 第二次收到的仍是错件。两次答复都保留。 |

再试一次，把拒交的完整交接接在相符答复后面。**同问不同答要保留两边。** 再交一次正确文件不会解除争议。若改用同一原案另起的调查，即使账上也增加 25 元，它也无法替原问题作答。顾客是否收到钱仍需收款侧记录。

## 何时停手

- 退出码 0 表示复算通过且无待查标记。2 表示复算通过但保留复核标记或待办。3 表示停止，保留现场，先检查命令指出的文件或收件序号。若给出复核命令，先核对已经保存的目录。
- `--en` 显示英文，`--json` 输出结构化结果，分别使用。`report.timeline` 保留原建议和每份交接的影响。`answered_slots` 只指当时正在等待的原问题，`replies` 还会追踪已经答过却又收到不同答复的原问题。核对 `questions`、`queue` 和 `unconfirmed` 了解现在的答复、待办和仍需核对的取件经过。
- 合并后的续查只做本地复算，不触发 SDK、保管人取件或退款。仍有选件记录未核实时，请保管人[另查原记录](REFUND_PICKUP.md#上一班尝试过取件吗)。程序断线留下的未答题也继续保留。商家已入账或已回滚均不授权重发。

## English

Use the commands above from the same trusted source version with CPython 3.11 or 3.12 and SQLite. Start with the [combined shift](REFUND_JOIN.md#english) or the last follow-up folder and its independently retained report digest. Verify the whole folder before opening its page. For each later delivery supply one complete desk handoff and its own independent file digest. Use a new output directory each time. Keep the last report digest separately. Up to 12 deliveries are recorded, including copies.

The current queue stays fixed as you select a receipt to inspect the advice and observations at that point. A matching answer to step 2 on request 01 leads to a ¥25 increase and one matching receipt. Another investigation can show the same posting while the original question remains open. A refusal and a delivery to that question disagree. Copies cannot resolve the disagreement. A later correction preserves the earlier mistake.

Move the whole latest folder to a trusted reviewer. Recheck with `desk-shift --check DIR REPORT_PIN`. No originals outside it, holder logs, SDK or network are required. Use `--en` for English or `--json` for structured output. Exit 0 indicates no review flag, 2 retains review work and 3 stops verification. The report cannot establish freshness, issuer, actual holder access, completeness or customer settlement. It grants no pickup or refund authority.
