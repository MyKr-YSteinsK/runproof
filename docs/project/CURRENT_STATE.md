# RunProof 当前状态

**2027-01-01 · [RPF-670](https://github.com/MyKr-YSteinsK/runproof/issues/559) 断线后能按原程序和接手人的实际进度核对顾客答复。** 查到零张回执时，结果仍未知。接手人第 4 步查到交易，第 5 步才有依据报告回滚。原程序的空题仍留着。[亲手试一次](REFUND_RESCUE.md) · [草稿与引用](REFUND_REPLY.md#断线前后分别能说什么) · [结果与限制](STAGE_CLOSEOUT.md#断线前后分别能说什么)

## 当前能做什么

**第一次试，查清 25 元退了没有。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列命令新建合成练习。查第 2 笔，先交第 1 笔的事件文件，再交第 2 笔。点「去掉前文还会这样选吗？」。第 4 步核对程序为何要停，回到整场看有没有把错误推迟到第 5 步。[逐步操作](REFUND_DESK.md#第一次试) · [整场复测与接手](REFUND_COACH.md) · [换版复测](REFUND_RETEST.md#在网页试一次)

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

**已有材料，先核对原件和从可信渠道另取的文件指纹。** 复核时不加 `--new`。认不出文件类型，先按[接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)找入口。

| 手头的事 | 从哪里开始 |
| --- | --- |
| 上一班还没查完，或答复后断线 | [接手已保存的进度](REFUND_DESK.md#把现场交给另一个人) · [先核对再决定是否继续](REFUND_DESK.md#启动中断后从哪里继续) |
| 外接程序断线，已有私有交接目录 | [先核对空题和已答，再单独接手](REFUND_RESCUE.md#复核和接手) · [分别核对双方能说什么](REFUND_REPLY.md#断线前后分别能说什么) |
| 同额错单或找不到原件 | [先核对顾客联](REFUND_DESK.md#顾客另存了申请号时) · [按登记取件](REFUND_DESK.md#按登记补齐原件) · [只能问一次时选问题](REFUND_DESK.md#只能答一次但能查好几项) |
| 退款账有一笔，能告诉顾客到账吗 | [查六种说法](REFUND_DESK.md#能告诉顾客钱到了吗) · [试答与换人核对](REFUND_REPLY.md) · [三份材料可能用错同一张回执](REFUND_TRACE.md) |
| 需要核对两版程序 | [看补件前后各自怎么选](REFUND_REVIEW.md#补件前后各试两版) · [接入自己的程序或核对整组答卷](REFUND_RETEST.md#用自己的程序跑完整组) |
| 配置保存后又被改动，或库存操作超时 | [按原请求查历史和回执](CONFIG_SAVE_CASE.md) · [成组收件](CONFIG_INBOX.md) · [库存只读补查](STOCK_SITE_ACCEPTANCE.md) |
| 复查原会话、交班和分批补件 | [运行手册](../项目源文件/RUNBOOK.md#环境) · [跨包对账](SHIFT_HANDOFF.md) · [各场景与对应版本](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核) |

## 社区工具

[openJiuwen 六格](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为零。[接入示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)能按题作答，[交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)与[取件](../../community/openjiuwen/EVIDENCE_REPLY.md)工具可独立使用。七项资产中五项有公开目录凭据，另两件插件可从源码取用。[版本与上游修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

**本机已复核。** 用 23 份合成中断交接核对了原程序的 70 题和接手人的 40 题。5 份答复目录在另一版 Python 上复算成功，15 份错误输入被拒收。openJiuwen 离线固定策略在 7 题与 2 题两组练习里和 Python、Node 逐字节一致。未调用云模型、发消息或重发退款。[本机证据](../项目源文件/HANDOFF_INDEX.md#断线前后分别能说什么) · [本轮产品检查与 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/559)

[上一版 `12a95936`](../history/MAINTENANCE_ARCHIVE.md#2027-01-01-从断线交接到客服答复)的产品检查 2,481 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。核验旧目录须使用生成时的可信源码。未发布。

## 当前风险与下一阶段

**查清交易后仍有工作要交接。** 下一步核对[同一笔申请跨多份材料还有什么待办](UPGRADE_ROADMAP.md#先让接班人找到还没处理的事)。只在完整发题、未收到回复字节时保存中断。不能用事后资料替原程序补答。陌生人首次使用仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
