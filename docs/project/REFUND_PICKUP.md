# 只能补一件，Agent 会先查哪笔退款

[English](#english) · [接班清单](REFUND_SHIFT.md) · [实测结果](STAGE_CLOSEOUT.md#只能补一件时能多查清几笔) · [复核示例](../项目源文件/HANDOFF_INDEX.md#只能补一件时能多查清几笔)

三笔退款都是 25 元，保管人只同意取一次原件。**先看哪笔补对一份就能开始查账。** 如果有好几笔都合适，Agent 会请你挑一笔。如果有人拒交，先保留答复，停止催交。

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

- 整套结果目录只交可信接收人。`before/` 是完整的原接班清单。新目录另有 `report.json`、`index.html`，收到完整交接或成功补件后才有 `after.json`。保管人把同级 `.holder` 目录留在本地，运行人另存 `.react` 审计。不要把这些私有目录塞进交接目录。
- **先验再打开页面。** 用接收目录和另外取得的**本次报告指纹**运行 `python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check DIR REPORT_PIN`。有新交接时还可按终端的 `desk-check` 命令单独复算它。两次检查都不会再次取件或运行 SDK。复算覆盖材料和判断，不能证明签发人、材料齐全、最新状态或保管端访问。
- **没有新进度时，先查保管端。** 查看终端给出的目录，依次核对取件意图 `intent.json`、实际尝试和读数 `collection.json`、关联报告指纹的 `result.json`。仅有预览和取件失败可能留下完全相同的可交接报告。记录不全、发生变化或结果不明时保留原件，先按给出的只读命令核对已写结果，转人工处理。不要换位置再取。
- 退出 **0** 表示材料没有复核标记，**2** 表示有待办或保留了早先的复核标记，**3** 表示核对停止。先核对状态和指纹。任何结果都不授权重发退款或通知顾客。

## English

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
