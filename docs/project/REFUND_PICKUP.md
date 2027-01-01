# 只能补一件，Agent 会先查哪笔退款

[English](#english) · [接班清单](REFUND_SHIFT.md) · [实测结果](STAGE_CLOSEOUT.md#只能补一件时能多查清几笔) · [复核示例](../项目源文件/HANDOFF_INDEX.md#只能补一件时能多查清几笔)

三笔退款都是 25 元，保管人只同意取一次原件。**先看哪笔补对一份就能开始查账。** 如果有好几笔都合适，[先比较各笔在四种答复下的下一步](REFUND_CHOICES.md)，由你决定是否选一笔。如果有人拒交，先保留答复，停止催交。

## 用同一批材料试两种选择

在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12。Windows 可按[运行手册](../项目源文件/RUNBOOK.md#环境)把下方的 `python` 换成 `& $py`。这是一次新练习。已有接班清单直接看[接班后怎么收件](#接班后怎么收件)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --out .local/preview
```

1. 先看终端的 **Agent 建议 #04**。打开自己刚生成的 `.local/preview/index.html`，切换三笔申请。申请号表示哪笔退款，带 `#` 的数字表示这次清单里的文件位置。此时还没从保管目录取件。
2. 保存报告指纹。复制终端最后一条带 `--next` 和 `--sample-archive` 的命令。它使用原清单，另建一份合成归档。打开新页面，核对申请 02 的第 2 至 5 步，商家账待查从 **3 笔降为 2 笔**。
3. 想做对照，再复制第 2 步的练习命令，末尾加 `--select 1`。这是同一组输入上的**另一场模拟**。拿到申请 01 的工单后还缺事件文件，仍有 3 笔待查。仅限合成练习。取件结果不明时先核对保管记录。

| 补件前 | 可向谁核对 | 这次能查到哪里 |
| --- | --- | --- |
| 申请 01 · #01 与 #05 相同 | 先找工单发起人 | 缺两件。交回工单后停在下一问，不取第二件。 |
| 申请 02 · #02 已有后续 #04 | 事件文件维护者 | 第 1 步交错文件，第 2 步补对，第 3 步读到回滚、金额变化 0 元，第 4 步回执 0 张，第 5 步确认回滚。仍须追查错件。 |
| 申请 03 · #03 | 交易系统值班人 | 两件都在，交易状态读不到。不要用一份新附件代替查账。 |

申请 02 查清后仍有 **3 笔要跟进**，包括那次错件。点「查看原接班清单」核对原记录。金额相同、文件更多、回执为空都不能单独说明交易结果。商家已记账也不能证明顾客收到了钱。

## 接班后怎么收件

每次使用与材料对应的可信源码，在项目 `.local` 下核对。先用 `desk-shift --check SHIFT PIN` 验[整套接班清单](REFUND_SHIFT.md#接收材料)。其中 `PIN` 是从可信渠道独立取得的那份清单的 SHA-256。还有未查清的申请时，复制终端打印的 `--next` 行预览，或替换下面的占位符。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --next SHIFT PIN
```

| 此刻手里有什么 | 在预览命令末尾加什么 |
| --- | --- |
| 只有原清单 | 不加参数。只比较当前缺件，另存一份预览。可用 `--select N` 指定一个合资格的当前文件编号，查看选择。 |
| 保管人明确许可的本机合成归档和独立指纹 | 加 `--archive DIR ARCHIVE_PIN`。需要指定时另加 `--select N`。多笔并列或全都缺两份时，不指定就不取。 |
| 已经收到另一份完整交接与其独立指纹 | 只加 `--received FILE FILE_PIN`。不指定文件号，不取件，不启动 SDK。原清单最多 12 份，这里可以另交 1 份。 |
| 只想做合成对照 | 加 `--sample-archive`。练习建档单列，三笔读取 6 份，六笔读取 12 份。之后才看登记、核对许可，最多尝试打开 1 个候选文件。 |

从现有三笔或六笔原案创建练习用 `desk-shift --example-case CASE CASE_PIN`。要看框架实际调度，按[本机环境说明](../项目源文件/RUNBOOK.md#准备-openjiuwen)准备后，在选择或取件命令末尾加 `--sdk-python $sdkPy`。每条命令另存新目录，可用 `--out .local/新目录名` 指定。

**Agent 能看到什么？** 主机先复算原案和交接，把同一问题的副本合并计数，排除过期、未定位、有拒交或分歧等不能直接取件的位置。选件工具只收到「缺一件」和「缺两件」各有几笔。只有一笔只缺最后一件时才建议它。框架用固定策略实际调度工具，保管端另查登记、许可和原始字节。主机核完内容才把新答复交回原调查。全程不请求云模型。

**收到报告能说明什么？** 在[七份交接](REFUND_SHIFT.md)中，原 #03 等事件文件，#06 保留拒交。若只把这两份组成清单，它们在新清单里排第 1 和第 2。同一问题上已有分歧，暂停取件。此后若主动收到原 #04，可查到第 5 步回滚，也补上了第一份等待的原件。若收到原 #05，第 3 步也有回滚依据，但这条独立调查没有回答原来的问题。两种情况都不能抹掉拒交或替断线程序补答。

## 留下可复核的结果

两位同事分头做了补件，各自有完整目录和独立指纹时，可以[合并核对](REFUND_JOIN.md)。每份提供一次 `--join DIR REPORT_PIN`。请保留 `before/`，不要只取出 `after.json` 重新拼清单。 已有合并目录，又收到完整交接时，可以[从那次建议接着核对](REFUND_FOLLOW.md)。

- 整套结果目录只交可信接收人。`before/` 是完整的原接班清单。新目录另有 `report.json`、`index.html`，收到完整交接或成功补件后才有 `after.json`。保管人把同级 `.holder` 目录留在本地，运行人另存 `.react` 审计。不要把这些私有目录塞进交接目录。
- **先验再打开页面。** 用接收目录和另外取得的**本次报告指纹**运行 `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR REPORT_PIN`。有新交接时还可按终端的 `desk-check` 命令单独复算它。两次检查都不会再次取件或运行 SDK。复算覆盖材料和判断，不能证明签发人、材料齐全、最新状态或保管端访问。
- **没有新进度时，先查保管端。** 只看建议、没获准、没读到和读到错件都可能留下完全相同的报告。[用单独保留的指纹核对取件经过](#上一班尝试过取件吗)。记录不全或结果不明时保留原件，转人工处理。不要换位置再取。
- 退出 **0** 表示材料没有复核标记，**2** 表示有待办或保留了早先的复核标记，**3** 表示核对停止。先核对状态和指纹。任何结果都不授权重发退款或通知顾客。

## 上一班尝试过取件吗

申请 02 的事件文件仍未补齐。只看交接报告，你不知道上一班有没有试过打开它。**先找当时的保管人。** 取件有完整回单时，终端最后一条带 `--holder-log` 的命令供保管人自己复核。保管记录和这条命令都留在本地。普通收件人只用上方不带它的 `--check`。

1. 在可信源码的 `.local/` 下分别保留交接目录和保管记录目录。保管记录只需 `intent.json`、`collection.json`、`result.json` 三个文件，勿补写缺页。核对时不需要原归档或 SDK。
2. 找出当时在独立可信位置保存的两枚指纹。第一枚来自交接报告，第二枚来自终端的「保管人私存结果指纹」或当时 JSON 的 `holder_this_command.result_sha256`。如果今天才从待查的文件算出一枚，不能用它证明文件从未改过。
3. 复制原保管命令，或在下方替换两个目录和两枚指纹。换目录只改路径。原始接班清单、主动来件和没有选中问题的报告都不能代替取件报告。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR REPORT_PIN --holder-log LOG RESULT_PIN
```

| 保管记录写了什么 | 接班人可以确认到哪一步 |
| --- | --- |
| 尝试 0，完整读回 0 | 这份记录停在候选文件之前。看原因，可能是没有许可、登记不全或出现多个位置。 |
| 尝试 1，完整读回 0 | 已开始检查候选，未拿到完整文件。不能据此断定读了零字节。 |
| 尝试 1，完整读回 1 | 先看相符、错件还是输入版本无法确认。只有相符且能从原调查重建新进度，才看后续查账结果。 |

样例建档、检查登记和读取候选分开计数。**同一报告有几份回单时**，在同一命令末尾重复 `--holder-log LOG RESULT_PIN`，最多 12 组。相同回单的副本列在一起。不同回单逐份显示，无法排出先后或加总成实际访问次数。任何一组未通过都停止，保留输入序号和出错文件名。只核对记录和报告的对应关系，不能证明实际访问、许可来源或记录齐全。

**断线，没留下可信结果指纹。** 只用下方命令查三个文件是否在场，不打开内容。即使三个都在，仍显示经过未知，退出 2。保留现场，请保管人找原始记录。不要重新取件、补签或重发退款。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --holder-files LOG
```

[同一份报告，九种停手记录](STAGE_CLOSEOUT.md#同一份报告能证明取件经过吗) · [本机复核样本](../项目源文件/HANDOFF_INDEX.md#同一份报告能证明取件经过吗)

## English

When several colleagues worked from the same shift, [reconcile their complete reports](REFUND_JOIN.md#english). Keep each `before/` directory. A returned `after.json` alone cannot show what the original shift contained. [Check later handoffs](REFUND_FOLLOW.md#english) against the combined report.

Run this once from trusted source with CPython 3.11 or 3.12 and SQLite. Use an unused directory.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --out .local/preview --en
```

1. Open the preview you just generated. Request 01 needs two originals. Request 02 needs only an event log. File #04 supersedes #02 and shows the incorrect delivery. Request 03 already has both files but the transaction lookup failed.
2. Copy the printed `--next … --sample-archive` command. The picker sees only the two counts of eligible requests. The holder checks the grant and registration separately. File #04 receives the correct original at step 2. The agent reads the state and receipts before reporting rollback at step 5. Two merchant outcomes remain unknown. All three requests still have work, including tracing the wrong file.
3. For a separate synthetic comparison, append `--select 1` to that practice command. Only the ticket arrives. No ledger read is possible. Never repeat a pickup whose outcome is unclear.

With an existing shift use `desk-shift --next SHIFT PIN` for a preview. Add `--archive DIR ARCHIVE_PIN` only for one authorized local synthetic archive. A tie or two missing originals requires an explicit eligible file number. Sample setup reads six or twelve files separately from the one candidate attempt. The optional pinned `--sdk-python` runs scripted openJiuwen tools offline.

Already received a complete handoff? Use `--received FILE FILE_PIN` with `--next` alone. A separate investigation can establish the merchant outcome while leaving an earlier question unanswered. Preserve all refusals and gaps. Never infer customer settlement or retry permission.

Keep the whole output private. Verify the directory with a separately trusted report digest using `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR REPORT_PIN --en` before opening the page. This needs no SDK or archive. Exit 2 keeps earlier flags or outstanding work. Exit 3 stops the check. The report cannot establish private access, issuer, completeness or freshness. Preserve the separate holder logs and reconcile any uncertain result before further action.

### Did the previous shift try to collect a file?

The same report can accompany a preview, a refusal of access, an incomplete read or a wrong file. Holders should privately save the last command containing `--holder-log` and the independent result digest printed with it. Keep this command and the log out of the handoff. The result digest is also in the original JSON output under `holder_this_command.result_sha256`.

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR REPORT_PIN --holder-log LOG RESULT_PIN --en
```

Use separate directories under `.local/`. Bring only the complete report directory and three private files in LOG, named `intent.json`, `collection.json` and `result.json`. The check never opens the archive. An attempt starts before the candidate is inspected. Zero complete reads cannot establish that zero bytes were read. A complete read can still be the wrong file. Check the reason and the verified follow-up.

Repeat `--holder-log LOG RESULT_PIN` for up to 12 receipts for the same report. Every copy must pass. Different receipts show separate accounts, without establishing chronology or a count of real accesses. If the saved digest is missing, use `desk-shift --holder-files LOG --en` to check file presence only. Even three present files leave the history unknown. Preserve them and consult the holder. No result grants another pickup or refund.
