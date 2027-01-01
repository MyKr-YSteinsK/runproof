# RunProof 当前状态

**2027-01-01 · [RPF-679](https://github.com/MyKr-YSteinsK/runproof/issues/568) 能发现改版后才出现的错误。** 三道原题全答得一样，新程序却把另一笔已入账的 25 元说成回滚。报告保留两版逐步看到的材料和答复，能指出在哪一步该拦住它。[第一次试](REFUND_REGRESSION.md) · [原题都同答还有哪里会出错](STAGE_CLOSEOUT.md#原题都同答还有哪里会出错)

## 当前能做什么

**第一次试，查清 25 元退了没有。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列命令新建合成练习。查第 2 笔，先交第 1 笔的事件文件，再交第 2 笔。点「整场复测与接手」→「回执后查交易」→ 第 4 步，模拟答复前断线。再换「记忆干扰」，看同一处的错误提议。[逐步操作](REFUND_DESK.md#第一次试) · [去掉前文再问](REFUND_CONTEXT.md) · [换版复测](REFUND_RETEST.md#在网页试一次)

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

**已有材料，先核对原件和从可信渠道另取的文件指纹。** 复核时不加 `--new`。认不出文件类型，先按[接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)找入口。

| 手头的事 | 从哪里开始 |
| --- | --- |
| 改过程序，想确认原错有没有解决 | [按原题和全部记录复测](REFUND_REGRESSION.md#收到对照目录) · [收到改版报告](REFUND_REGRESSION.md#接收复测结果) |
| 收到几版答卷，想知道从哪一步看起 | [用相同材料对照第一处分歧](REFUND_DIAGNOSIS.md#用自己的答卷) · [原答、后续与共同风险](REFUND_COACH.md) |
| 都只差一件，想知道再交错会怎样 | [三笔练习、保留未答与核对来件](REFUND_CHOICES.md) · [本机对照](../项目源文件/HANDOFF_INDEX.md#交错一次后还有机会吗) |
| 多笔待查，只能补一件或已经收到新交接 | [先看选件依据，核对补件后哪笔能查账](REFUND_PICKUP.md) · [核对完整交接](REFUND_SHIFT.md) |
| 同事分头补件，担心漏看一份或重复追问 | [合并 2 至 12 份报告，核对哪些判断变了](REFUND_JOIN.md) |
| 合并后又收到一份调查 | [核对当时的建议、商家结果和原问题](REFUND_FOLLOW.md#接收已有交接) · [错件、更正、拒交与副本](../项目源文件/HANDOFF_INDEX.md#商家已入账原问也答了吗) |
| 取件后断线，或同一报告有不同取件记录 | [核对原问题、保管记录与报告](REFUND_PICKUP.md#上一班尝试过取件吗) · [对照样本](../项目源文件/HANDOFF_INDEX.md#同一份报告能证明取件经过吗) |
| 上一班还没查完，或答复后断线 | [接手已保存的进度](REFUND_DESK.md#把现场交给另一个人) · [先核对再决定是否继续](REFUND_DESK.md#启动中断后从哪里继续) |
| 外接程序断线，已有私有交接目录 | [按申请接班与补查](REFUND_SHIFT.md#接收材料) · [只接未答的一问](REFUND_RESCUE.md#复核和接手) · [分别核对双方能说什么](REFUND_REPLY.md#断线前后分别能说什么) |
| 同额错单或找不到原件 | [先核对顾客联](REFUND_DESK.md#顾客另存了申请号时) · [按登记取件](REFUND_DESK.md#按登记补齐原件) · [只能问一次时选问题](REFUND_DESK.md#只能答一次但能查好几项) |
| 退款账有一笔，能告诉顾客到账吗 | [查六种说法](REFUND_DESK.md#能告诉顾客钱到了吗) · [试答与换人核对](REFUND_REPLY.md) · [三份材料可能用错同一张回执](REFUND_TRACE.md) |
| 需要核对两版程序 | [看补件前后各自怎么选](REFUND_REVIEW.md#补件前后各试两版) · [接入自己的程序或核对整组答卷](REFUND_RETEST.md#用自己的程序跑完整组) |
| 配置保存后又被改动，或库存操作超时 | [按原请求查历史和回执](CONFIG_SAVE_CASE.md) · [成组收件](CONFIG_INBOX.md) · [库存只读补查](STOCK_SITE_ACCEPTANCE.md) |
| 复查原会话、交班和分批补件 | [运行手册](../项目源文件/RUNBOOK.md#环境) · [跨包对账](SHIFT_HANDOFF.md) · [各场景与对应版本](../history/MAINTENANCE_ARCHIVE.md#2026-12-30-调查台换版复核) |

## 社区工具

[openJiuwen 六格](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为零。[接入示例](../../community/openjiuwen/examples/refund_consult_pair.mjs)能按题作答，[交接](../../community/openjiuwen/EVIDENCE_HANDOVER.md)与[取件](../../community/openjiuwen/EVIDENCE_REPLY.md)工具可独立使用。七项资产中五项有公开目录凭据，另两件插件可从源码取用。[版本与上游修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

**本机已复核。** 四次外接程序实答分别找出误报回滚、推迟重发提议、整场查清但单问建议重发和转人工未查清。另用六份已有答卷交叉复算 450 组。原题中有 256 次无法直接比较，保留未知。零次重发、零次云模型调用。[复算命令](../项目源文件/HANDOFF_INDEX.md#原题都同答还有哪里会出错) · [本轮产品检查和 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/568)

[调查台](REFUND_DESK.md#不知道文件位置时先问什么)可查看各个问法能区分几份、遇到平局如何选。答复丢失后只读核对，拒答时没有打开候选。页面文件缺失时，启动命令指向程序文件检查，保留原件和原指纹。

[上一版 `9be32c45`](../history/MAINTENANCE_ARCHIVE.md#2027-01-01-从程序分歧到复测新版)的产品检查 2,570 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。旧目录用生成时的可信源码复算。未发布。

## 当前风险与下一阶段

**下一步核对[谁在给出改版答复](UPGRADE_ROADMAP.md#谁在给出改版答复)。** 区分程序自己逐题调查、停手后的接班和读入已有答卷。首次使用者的实际操作仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
