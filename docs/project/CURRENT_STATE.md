# RunProof 当前状态

**2026-12-30 · [RPF-664](https://github.com/MyKr-YSteinsK/runproof/issues/553) 让同一笔退款从调查到复核都能逐步追查。** [实验台](REFUND_LAB.md)标出两版第一次做出不同选择的位置。点一步看当时的证据，单独补问绕开的题。Web 可按当前页的结果筛选。总览将通过、失败和未计入的次数分开，能看出两组同为 100% 时各有多少有效样本。离线详情可直接刷新。[结果与限制](STAGE_CLOSEOUT.md#同一次退款在两条路径上发生了什么) · [下一步](UPGRADE_ROADMAP.md#下一轮先验哪三件事)

## 当前能做什么

**第一次试，查清 25 元退了没有。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。运行下列命令会新建合成练习。查第 2 笔，先交第 1 笔的事件文件，再交第 2 笔的。交易已回滚，错件仍须追查。选「对照这笔的两条路径」，再选「单题补测」。点「本机核验」试一次旧答复。[逐步操作](REFUND_DESK.md#第一次试) · [换版复测](REFUND_RETEST.md#在网页试一次)

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

**已有材料，先核对原件和从可信渠道另取的文件指纹。** 复核时不加 `--new`。认不出文件类型，先按[接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)找入口。

| 手头的事 | 从哪里开始 |
| --- | --- |
| 上一班还没查完，或答复后断线 | [接手已保存的进度](REFUND_DESK.md#把现场交给另一个人) · [先核对再决定是否继续](REFUND_DESK.md#启动中断后从哪里继续) |
| 同额错单或找不到原件 | [先核对顾客联](REFUND_DESK.md#顾客另存了申请号时) · [按登记取件](REFUND_DESK.md#按登记补齐原件) · [只能问一次时选问题](REFUND_DESK.md#只能答一次但能查好几项) |
| 退款账有一笔，能告诉顾客到账吗 | [查入账和到账分别需要什么证据](REFUND_DESK.md#能告诉顾客钱到了吗) · [三份材料可能用错同一张回执](REFUND_TRACE.md) |
| 需要核对两版程序 | [看补件前后各自怎么选](REFUND_REVIEW.md#补件前后各试两版) · [接入自己的程序或核对整组答卷](REFUND_RETEST.md#用自己的程序跑完整组) |
| 配置保存后又被改动，或库存操作超时 | [按原请求查历史和回执](CONFIG_SAVE_CASE.md) · [成组收件](CONFIG_INBOX.md) · [库存只读补查](STOCK_SITE_ACCEPTANCE.md) |
| 复查原会话、交班和分批补件 | [运行手册](../项目源文件/RUNBOOK.md#环境) · [跨包对账](SHIFT_HANDOFF.md) · [各场景与对应版本](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核) |

## 社区工具

[openJiuwen 六格](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为零。[接入示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)能按题作答，[交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)与[取件](../../community/openjiuwen/EVIDENCE_REPLY.md)工具可独立使用。七项资产中五项有公开目录凭据，另两件插件可从源码取用。[版本与上游修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

**本机已复核。** 九份交接对应八条记录、两道补题。Node.js 与 openJiuwen 固定策略的答卷一致。另一套程序两次建议重发，均被拦截。旧答卷和改动过的页面均被拒收。未调用云模型，未重发退款。[本机证据](../项目源文件/HANDOFF_INDEX.md#核对当前界面和交接目录) · [本轮产品检查与 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/553)

[上一版 `3059f90d`](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-旧版实验台的复核入口)的产品检查 2,411 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。核验旧目录须使用生成时的可信源码。未发布。

## 当前风险与下一阶段

**两套规则沿途各答 489 步，逐步相同。** [单问 24 道空回执题](STAGE_CLOSEOUT.md#绕开危险以后怎么补测)才发现其中一套会建议重发。补答不能改写当时的步骤，也不能证明答题人身份或交齐了所有材料。下一步优先核对「已入账」能否支持「已到账」。陌生人首次使用仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
