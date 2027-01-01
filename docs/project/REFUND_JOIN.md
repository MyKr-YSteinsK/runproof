# 两位同事分头补件，接班后先查哪笔

[English](#english) · [单份补件](REFUND_PICKUP.md) · [原接班清单](REFUND_SHIFT.md) · [运行环境](../项目源文件/RUNBOOK.md#环境)

**先对照两份报告是不是从同一份清单出发，再决定下一问。** 例子里三笔退款都是 25 元。一位同事找到了申请 02 的事件文件，另一位找到了申请 01 的工单。第二位并没有收到第一位的调查结果。合并时保留两条实际经过，不能把它们接成同一场对话。

## 在同一批合成材料上试一次

从可信的 RunProof 源码根目录运行，使用带 SQLite 的 CPython 3.11 或 3.12。Windows 可用运行手册里的 `& $py` 替换 `python`。目录名要用新的。以下命令只适用于练习。已有报告可直接做第 3 步。

1. 建立三笔合成退款，先获得原清单。这一步不向保管人取件。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --new --out .local/team-start
```

2. 复制终端最后一行带 `--next` 和 `--sample-archive` 的练习命令。第一次在末尾加 `--out .local/team-events`。第二次用同一条原命令，末尾加 `--select 1 --out .local/team-ticket`。两次练习各建独立样例归档，各取一件。分开保存两次输出中只带 `--check`、不含 `--holder-log` 的命令行的 64 位报告指纹。**不要使用原清单的指纹、单个文件的指纹或保管记录的指纹代替。**

3. 用上述两个指纹依次替换下面的 `EVENTS_PIN` 和 `TICKET_PIN`。已有材料时，每份给出完整的单份补件目录和单独取得的报告指纹，共 2 至 12 份。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --join .local/team-events EVENTS_PIN --join .local/team-ticket TICKET_PIN --out .local/team-review
```

4. 打开自己刚生成的 `.local/team-review/index.html`，看右侧“全部报告”，再点左侧的两份报告。编号按指纹排序，与提交先后无关。带 `#` 的是文件编号。展开“逐份查证”核对具体步骤。

| 能看到什么 | 商家待查 | 此时可以判断什么 |
| --- | ---: | --- |
| 原清单 | 3 笔 | 申请 02 只差事件文件，申请 01 还差两件。 |
| 漏看事件文件的报告 | 3 笔 | 申请 01 和 02 都只差一件，不能唯一推荐。 |
| 漏看工单的报告 | 2 笔 | 申请 02 已确认回滚。申请 01 还差两件，单补一件不足以查账。 |
| 两份都在 | 2 笔 | 申请 01 只差事件文件。核对该申请第 2 步和事件文件维护者。 |

申请 02 的较早错件仍要追查。申请 03 的交易状态读不到，交给交易系统值班人核查。**两笔商家待查，加上一笔异常待追，三笔都还要跟进。** 商家入账不能证明顾客已到账。不要重发退款。

## 接收与独立复核

仅把完整合并目录交给可信接收人，另传合并报告的 SHA-256。接收人在可信源码的 `.local` 下先用独立指纹复核，再打开网页。移动目录后替换实际路径。

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check .local/team-review REVIEW_PIN
```

- 退出码 2 表示待办未清或保留了原来的复核标记。这个例子中两种情况都有。0 表示复核通过且没有标记待查事项。3 表示核对停止，保留原件，按报告序号和文件名查错，不采信部分结果。
- 每个来件目录连同页面、共同原清单和新进度都要核对。即使指纹重复，副本也必须逐份通过。目录里混入额外文件、两份原清单不同或文件被改过，都会停止。合并包保留一份 `before/`、每份不同报告的 `part-NN.json` 和新增的 `handoff-NN.json`。已有原件只指回原位置。原来的目录、保管记录和 SDK 均无需随包传递。
- 终端在合并时会显示交了几份。移交的报告只计不同指纹，不能反推交件人数或先后。`--json` 输出结构化结果，`--en` 切换英文，两者分别使用。想看本机框架如何调度，可按[SDK 准备说明](../项目源文件/RUNBOOK.md#准备-openjiuwen)在合并命令末尾加 `--sdk-python $sdkPy`。只有完整组合调度一次，省略对照与复核均由普通 Python 完成。
- 不足以判断此前是否取件时，请保管人另用[原报告和私有日志](REFUND_PICKUP.md)核对。同一申请仍在等待该持有人的原件时，先从推荐中排除。已查到账目也不能替另一条调查回答问题。拒交、错件、不同答复和原程序未答的题仍可追查。
- 终端若给出 `desk-check`，它只复查建议所依据的交接文件。合并与复核不联系任何人，不读保管目录，不追加退款。另存的指纹可以核对内容，无法证明签发人、最新状态或材料齐全。

**合并后又收到完整交接？** 保留整份目录和上一次保存的指纹，直接[核对迟到的答复](REFUND_FOLLOW.md)。只收到一份调查也能接着查。

## English

Two colleagues return independent reports from **one identical shift**. Follow the commands above with `--en`. Run the final practice command from step 1 twice, appending `--out .local/team-events` and then, on the original command, `--select 1 --out .local/team-ticket`. Save the two **report** digests from their separate `--check` lines without `--holder-log`. Choose `--en` or `--json` separately. Use them for `EVENTS_PIN` and `TICKET_PIN`. Supply 2–12 complete pickup folders, each with an independently retained digest. Use new output names.

The original suggests request 02. Without the event log report, two requests tie. Without the ticket report, request 01 still needs two files. With both, request 01 uniquely needs the event log. Request 02 was rolled back but its earlier mismatch remains. Request 03 still has no readable transaction state. The two missing outcomes and one known outcome with an issue all require attention. [Receive later handoffs](REFUND_FOLLOW.md#english) against this combined report.

Transfer the complete output privately. Send its report digest separately. Verify with `--check` in trusted source before opening the page, updating the folder path if moved. Exit 2 means checked with earlier flags or review pending, 0 means checked without a review flag, 3 means stopped. Retain originals on failure. No archive access, contact, model call or new refund. Neither the report nor its digest proves issuer identity, customer settlement, completeness, freshness or earlier archive access. A suggestion grants no permission to act.
