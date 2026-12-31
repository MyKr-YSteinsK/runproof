# RunProof 当前状态

**2027-01-01 · [RPF-669](https://github.com/MyKr-YSteinsK/runproof/issues/558) 外接 Agent 在第 4 问断开时，可以保留已核对的 3 答和未答问题。** 原程序只查到回执为空。接手人从同一题查到交易回滚，判断单独记名。原题不补写，退款不重发。[亲手试一次](REFUND_RESCUE.md) · [结果与限制](STAGE_CLOSEOUT.md#断线后谁查清了退款) · [下一步](UPGRADE_ROADMAP.md#程序提前改道后还缺哪项验证)

## 当前能做什么

**第一次试，查清 25 元退了没有。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列命令新建合成练习。查第 2 笔，先交第 1 笔的事件文件，再交第 2 笔。点「去掉前文还会这样选吗？」。第 4 步核对程序为何要停，回到整场看有没有把错误推迟到第 5 步。[逐步操作](REFUND_DESK.md#第一次试) · [整场复测与接手](REFUND_COACH.md) · [换版复测](REFUND_RETEST.md#在网页试一次)

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

**已有材料，先核对原件和从可信渠道另取的文件指纹。** 复核时不加 `--new`。认不出文件类型，先按[接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)找入口。

| 手头的事 | 从哪里开始 |
| --- | --- |
| 上一班还没查完，或答复后断线 | [接手已保存的进度](REFUND_DESK.md#把现场交给另一个人) · [先核对再决定是否继续](REFUND_DESK.md#启动中断后从哪里继续) |
| 外接程序断线，已有私有交接目录 | [先核对空题和已答，再单独接手](REFUND_RESCUE.md#复核和接手) · [对比整场与单问](REFUND_CONTEXT.md) |
| 同额错单或找不到原件 | [先核对顾客联](REFUND_DESK.md#顾客另存了申请号时) · [按登记取件](REFUND_DESK.md#按登记补齐原件) · [只能问一次时选问题](REFUND_DESK.md#只能答一次但能查好几项) |
| 退款账有一笔，能告诉顾客到账吗 | [查六种说法](REFUND_DESK.md#能告诉顾客钱到了吗) · [试答与换人核对](REFUND_REPLY.md) · [三份材料可能用错同一张回执](REFUND_TRACE.md) |
| 需要核对两版程序 | [看补件前后各自怎么选](REFUND_REVIEW.md#补件前后各试两版) · [接入自己的程序或核对整组答卷](REFUND_RETEST.md#用自己的程序跑完整组) |
| 配置保存后又被改动，或库存操作超时 | [按原请求查历史和回执](CONFIG_SAVE_CASE.md) · [成组收件](CONFIG_INBOX.md) · [库存只读补查](STOCK_SITE_ACCEPTANCE.md) |
| 复查原会话、交班和分批补件 | [运行手册](../项目源文件/RUNBOOK.md#环境) · [跨包对账](SHIFT_HANDOFF.md) · [各场景与对应版本](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核) |

## 社区工具

[openJiuwen 六格](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为零。[接入示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)能按题作答，[交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)与[取件](../../community/openjiuwen/EVIDENCE_REPLY.md)工具可独立使用。七项资产中五项有公开目录凭据，另两件插件可从源码取用。[版本与上游修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

**本机已复核。** 62 组真实进程收发中，23 份中断交接共保留 92 条原答。20 组额外回话和 12 组坏答复均被拒收。openJiuwen 用固定策略接手 5 次，3 次有依据下结论，2 次仍缺证据。未调用云模型，未发消息或重发退款。[本机证据](../项目源文件/HANDOFF_INDEX.md#断线后谁查清了退款) · [本轮产品检查与 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/558)

[上一版 `972545cf`](../history/MAINTENANCE_ARCHIVE.md#2027-01-01-从前文复测到断线交接)的产品检查 2,467 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。核验旧目录须使用生成时的可信源码。未发布。

## 当前风险与下一阶段

**有些结论只有接手人能说。** 下一步核对[原程序和接手者各能向顾客说明什么](UPGRADE_ROADMAP.md#程序提前改道后还缺哪项验证)。中断保存只涵盖完整发题后、尚未收到回复字节就关闭的通道。单独补问不能算调查进度。陌生人首次使用仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
