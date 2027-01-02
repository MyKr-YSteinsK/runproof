# RunProof 当前状态

**2027-01-02 · [RPF-697](https://github.com/MyKr-YSteinsK/runproof/issues/586) · [按需取证](WORKFLOW.md#按需取证)**。在两次读回内比较文件顺序、关联策略和 DeepSeek Flash 的实际选择。工具看不到预留量时，宿主用原件分开正常与矛盾两种情况。[实测结果与限制](STAGE_CLOSEOUT.md#两次查询能看到什么)

**2027-01-02 · [RPF-696](https://github.com/MyKr-YSteinsK/runproof/issues/585) · [整单复测](WORKFLOW.md#整单复测)**。让两个版本判断同一笔跨系统任务，查首个分歧和下游影响。库存一致时两版都通过，逐一抽掉回执后分别通过 1/5 和 5/5。可导入外部客户端答复，独立复核原案。[结果与限制](STAGE_CLOSEOUT.md#单步都答对仍可能重发整单)

**2027-01-02 · [RPF-695](https://github.com/MyKr-YSteinsK/runproof/issues/584) · [跨系统调查](WORKFLOW.md)与[事故复测](AGENT_LAB.md#从事故到回归用例)**。按任务依赖定位缺证，补一项后重算整单。选中一步或导入一笔业务变更，生成可交给两个版本的回归用例。可用[外部客户端](../../community/openjiuwen/examples/REGRESSION.md)或[只读 MCP 工具](WORKFLOW.md#让第三方-agent-自己选取证顺序)。[结果与边界](STAGE_CLOSEOUT.md#从订单调查到版本复测)

**2027-01-02 · [RPF-694](https://github.com/MyKr-YSteinsK/runproof/issues/583) · [模型复查](AGENT_LAB.md#同一笔变更给不给提示)**。新增 DeepSeek Flash 和 openJiuwen 的跨业务调查对照。11 笔完整配对中，有提示时查询从 28 次降至 21 次，有据判断从 5 笔增至 6 笔，全部为转人工。第 5 笔单列无效回复与一次被拦截的重发提议。[对照边界](STAGE_CLOSEOUT.md#提示改变了模型先查什么) · [实测与复算记录](../项目源文件/HANDOFF_INDEX.md)

**2027-01-02 · [RPF-693](https://github.com/MyKr-YSteinsK/runproof/issues/582) · [让 Agent 带着反馈复查](AGENT_LAB.md#让-agent-带着反馈复查)**。工作台可以保留原提议，查看补查过程和新判断，也能导入独立客户端的纠正记录。新 24 笔中 5 笔原判有据，补查后确认 7 笔、转人工 12 笔。固定顺序读 49 次，按反馈先查问题来源读 37 次。均为合成输入和离线规则。[对照和局限](STAGE_CLOSEOUT.md#提议被拦后怎样修正) · [证据索引](../项目源文件/HANDOFF_INDEX.md)

从 [Agent 工作台](AGENT_LAB.md) 进入[版本化业务变更](AGENT_LAB.md#业务变更调查)、[ConfigCenter 和 ACGN 原件核对](AGENT_LAB.md#原件复核)、[取证策略](AGENT_LAB.md#取证策略)和[历史模型停手后的宿主补查](AGENT_LAB.md#停手后只补查一次)。[此前各轮交付](../history/MAINTENANCE_ARCHIVE.md#2027-01-02-跨业务调查与取证策略)

## 当前能做什么

**第一次试，定位一笔超时订单。** [构建工作台](AGENT_LAB.md#第一次启动)后运行 `python -E -S -B -m demo.inquiry_lab serve --workflow`。选「核对订单示例」，查看物流为何不能重发。先复测这一步，再回到订单补入回执，观察通知还缺什么。

**单独调查退款。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列命令新建合成练习。[逐步操作](REFUND_DESK.md#第一次试) · [去掉前文再问](REFUND_CONTEXT.md) · [换版复测](REFUND_RETEST.md#在网页试一次)

```sh
python -E -S -B -X utf8 -m demo.refund_walk desk --new
```

**已有材料，先核对原件和从可信渠道另取的文件指纹。** 复核时不加 `--new`。认不出文件类型，先按[接手与证据索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)找入口。

| 手头的事 | 从哪里开始 |
| --- | --- |
| 改版后想知道哪一步还要修 | [按原题和全部记录复测](REFUND_REGRESSION.md#收到对照目录) · [只替换第一处改答](REFUND_INTERVENTION.md#先看第-5-份交接) · [收到实答](REFUND_INTERVENTION.md#核对整份目录) |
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

本机已核对浏览器、补件、命令行复算和独立 MCP 调用。四份合成样本共 8 次 DeepSeek 实测，网页与命令行只做离线回放。远端检出、产品 CI 和 Canonical 见 [RPF-697 交付记录](https://github.com/MyKr-YSteinsK/runproof/issues/586)。源码推送不代表发布。

## 当前风险与下一阶段

下一步评估[外部 Agent 的逐次取证记录](UPGRADE_ROADMAP.md)。当前可比较本机策略和固定模型记录，不能从外部程序的最终答案推断它实际查过什么。历史样本中的未知用量仍保留，不补发原请求。RPF-74 的历史反例保留。
