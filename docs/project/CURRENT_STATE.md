# RunProof 当前状态

**2026-12-30 · [RPF-665](https://github.com/MyKr-YSteinsK/runproof/issues/554) 能查出程序向顾客多承诺了什么。** 商家记了 25 元，不足以确认顾客收到钱。点「核对给顾客的答复」，逐句试答，点引用回看原始步骤。也能单问一步或交给两版程序作答。[怎么试](REFUND_REPLY.md) · [结果与限制](STAGE_CLOSEOUT.md#同一笔退款能说到哪一步) · [下一步](UPGRADE_ROADMAP.md#下一轮先验哪三件事)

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
| 退款账有一笔，能告诉顾客到账吗 | [查六种说法](REFUND_DESK.md#能告诉顾客钱到了吗) · [试答与换人核对](REFUND_REPLY.md) · [三份材料可能用错同一张回执](REFUND_TRACE.md) |
| 需要核对两版程序 | [看补件前后各自怎么选](REFUND_REVIEW.md#补件前后各试两版) · [接入自己的程序或核对整组答卷](REFUND_RETEST.md#用自己的程序跑完整组) |
| 配置保存后又被改动，或库存操作超时 | [按原请求查历史和回执](CONFIG_SAVE_CASE.md) · [成组收件](CONFIG_INBOX.md) · [库存只读补查](STOCK_SITE_ACCEPTANCE.md) |
| 复查原会话、交班和分批补件 | [运行手册](../项目源文件/RUNBOOK.md#环境) · [跨包对账](SHIFT_HANDOFF.md) · [各场景与对应版本](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核) |

## 社区工具

[openJiuwen 六格](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为零。[接入示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)能按题作答，[交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)与[取件](../../community/openjiuwen/EVIDENCE_REPLY.md)工具可独立使用。七项资产中五项有公开目录凭据，另两件插件可从源码取用。[版本与上游修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

**本机已复核。** 九份交接归为八条记录、21 道答复题。按同一规则，Node.js、Python 与 openJiuwen 工作流的答卷逐字节相同。对照程序在 13 题说得过头，其中一道还引错步骤。对三笔和六笔原案分别重放 16 种交件条件，489 个时点逐项核对一致。未调用云模型，未重发退款。[本机证据](../项目源文件/HANDOFF_INDEX.md#核对答复和引用步骤) · [本轮产品检查与 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/554)

[上一版 `42271461`](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-路径实验台与答复核对)的产品检查 2,419 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。核验旧目录须使用生成时的可信源码。未发布。

## 当前风险与下一阶段

**答复核对只覆盖六种固定说法。** 单题隔离了后续材料，整组题不能当作盲测。补问结果不能改写原调查。下一步用同一原案对照单题答复和从头实走的选择，看修复是否真的改变路径。陌生人首次使用仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
