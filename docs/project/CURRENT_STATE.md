# RunProof 当前状态

**2027-01-02 · [RPF-692](https://github.com/MyKr-YSteinsK/runproof/issues/581) [停手后的一次补查](AGENT_LAB.md#停手后只补查一次)**。工作台可对比模型原提议、宿主补查和独立裁决，下载三份文件离线复核。DeepSeek 新 12 案中原提议符合预期 8 项，核验后 9 项，补读 6 次后 12 项。含三笔矛盾历史，全部保留人工复核。[限制与对照](STAGE_CLOSEOUT.md#停手后的一次补查) · [证据入口](../项目源文件/HANDOFF_INDEX.md)。下一步用独立接入方的版本化业务变更验证补查能否跨业务复用。

**2027-01-02 · [RPF-691](https://github.com/MyKr-YSteinsK/runproof/issues/580) [取证策略](AGENT_LAB.md#取证策略)**。工作台按同案比较两种固定顺序、自适应和 DeepSeek 实测回放，可下载原件独立复核，也能用自己的配置快照试算。16 案自适应读取 26 次，反转历史频次后需 33 次。模型第 7 案提前停手。[对照和局限](STAGE_CLOSEOUT.md#先查什么会影响调查成本) · [回执](../项目源文件/HANDOFF_INDEX.md)。下一步验证模型停手后何时值得补读历史，保留缺证时的人工复核。

**2027-01-02 · [RPF-690](https://github.com/MyKr-YSteinsK/runproof/issues/579) [原件复核](AGENT_LAB.md#原件复核)**。配置保存和 ACGN 作品详情可在网页选择原件，核对后换人重开。配置支持补件前后对照和按原件重放已有只读 Agent 轨迹。ACGN 仅核对现状。41 组输入、55 次 CLI 和实际 openJiuwen 轨迹已在本机核对。[结果和局限](STAGE_CLOSEOUT.md#原生材料保留专用核验) · [证据入口](../项目源文件/HANDOFF_INDEX.md)。下一步在新样本上比较自适应取证的误判和成本。

**2027-01-02 · [RPF-689](https://github.com/MyKr-YSteinsK/runproof/issues/578) [业务变更调查](AGENT_LAB.md#业务变更调查)**。可导入有版本的单对象变更，分别看原提交与当前字段，筛选被拦和多余停手的建议，修改条件复算，再用原件独立核对。独立预订程序、8 个示例和预先封存的 32 个跨业务案例均已走通。后者的 openJiuwen 固定策略 71 次查询得到 32 项有据建议，只读现状时为 32 次查询、13 项有据。首轮暴露并修复无关备注引起的误报。[边界与下一步](STAGE_CLOSEOUT.md#业务有版本时分别核对原提交与现状) · [证据索引](../项目源文件/HANDOFF_INDEX.md)。

**2027-01-02 · [RPF-688](https://github.com/MyKr-YSteinsK/runproof/issues/577) [Agent 故障评测](AGENT_LAB.md)**。维护者可接入外部程序，在同一批配置和退款事故里比较原提议、核验后的处置和第一次分歧。独立 Python 客户端跑完 22 案，修复版从 12 项提议正确提高到 22 项，交换顺序找回同样 10 项退步。两者均为固定策略。[本轮证据](STAGE_CLOSEOUT.md#用同一笔事故复测-agent) · [接手与复跑](../项目源文件/HANDOFF_INDEX.md)。

工作台可复算 DeepSeek 实测文件、ConfigCenter 保存调查及 ACGN 详情。网页不发起模型调用。先看配置 12，再试带原件与缺原件的对照。下一步优先用独立接入方的留出样本验证泛化。旧的退款调查台保留。

**2027-01-02 · [RPF-687](https://github.com/MyKr-YSteinsK/runproof/issues/576) [接班复核](REFUND_DESK.md#接班复核)**。可按原因和进度找单，在本机标记已读、接手。后续调查会把旧标记转为复核提醒，离开待办也会保留提醒。[复核和断线恢复](STAGE_CLOSEOUT.md#接手后调查又变了) · 可直接对比接手时和现在的处理要求。下一步可按证据来源定位哪些原件仍缺、哪些已补。

**2027-01-02 · [RPF-686](https://github.com/MyKr-YSteinsK/runproof/issues/575) [整簿交班](REFUND_DESK.md#整簿交班与变化对照)**。待办笔数和申请额都没变，仍发现 1 笔从等待补件变为缺件停止。页面按交班码对照，离线命令复算两份交班文件。[实测与边界](STAGE_CLOSEOUT.md#两次交班都是九笔)。

**2027-01-02 · [RPF-685](https://github.com/MyKr-YSteinsK/runproof/issues/574) [全簿看板和待办](REFUND_DESK.md#查看全簿和待办)** 跨批次按最新位置去重，可查错件、待补件和转人工原因。重开 21 笔已接手的本机合成工单，找回 9 笔待跟进，筛「转人工 超过5000元」定位第 31 笔。[数据和限制](STAGE_CLOSEOUT.md#跨批次找回待办)

**2027-01-02 · [RPF-684](https://github.com/MyKr-YSteinsK/runproof/issues/573) [批量核对订单](REFUND_DESK.md#一次查一组订单)** 预览筛选后最多 12 笔未开始订单，逐笔保存，可暂停、续查和单笔交接。本机 openJiuwen 核对 7 笔紧急微信订单，3 笔入账、2 笔回滚、2 笔转人工。另测丢失第二笔响应，只读核对后从第三笔继续。[验证与限制](STAGE_CLOSEOUT.md#七笔紧急退款)

**2027-01-01 · [RPF-683](https://github.com/MyKr-YSteinsK/runproof/issues/572) [240 笔订单](REFUND_DESK.md#按订单查退款)** 8 类业务、6 个渠道、11 种原因，可搜索、筛选、续查。240 笔逐一提交匹配原件并复算，86 笔入账、88 笔回滚、66 笔转人工。系统使用本机合成原案。

**2027-01-01 · [RPF-682](https://github.com/MyKr-YSteinsK/runproof/issues/571) [整组工单可跨次续查](REFUND_DESK.md#保存与恢复整组工单)** 普通调查首次加 `--save-worklist .local/refunds`，以后使用页面或终端给出的重开命令。openJiuwen 本机连续两次重启均找回六笔原进度。第 2 笔补齐后核实回滚，仍需人工追查错件。

**2027-01-01 · [RPF-681 rev-2](https://github.com/MyKr-YSteinsK/runproof/issues/570#issuecomment-8280590003) [退款工单与交班](REFUND_DESK.md#退款工单与交班)** 普通调查台按退款单保留进度。切换后从已核对的位置续查，结论下可复制交班摘要。实际操作用本机合成原案，独立核验仍使用交接原件。

**2027-01-01 · [RPF-680](https://github.com/MyKr-YSteinsK/runproof/issues/569) 能查出只修第一处还会漏掉的错误。** 空回执时两版程序都想重发，改成先查交易再交还给它们。一版能报告回滚，另一版又想再退一次。两次提议都被拦下。[第一次试](REFUND_INTERVENTION.md) · [核对工作流的实际作答](STAGE_CLOSEOUT.md#改对一步后谁来查)

## 当前能做什么

**第一次试，查清 25 元退了没有。** 在可信源码根目录使用带 SQLite 的 CPython 3.11 或 3.12。下列命令新建合成练习。查第 2 笔，先交第 1 笔的事件文件，再交第 2 笔。点「Agent 策略对比」→「只改第 4 步，先查交易」。看第 5 步拿到相同交易结果后，哪一版仍想重发。打开每步证据能追到原件。[逐步操作](REFUND_DESK.md#第一次试) · [去掉前文再问](REFUND_CONTEXT.md) · [换版复测](REFUND_RETEST.md#在网页试一次)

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

**本机已复核。** openJiuwen 0.1.21 分别执行五套固定策略，共 226 次公开作答。前两套各有 49 次，前 47 次选择相同，交还后的两次选择不同。另用 144 条记录复算十种策略。零次重发、零次云模型调用。[两份完整结果](../项目源文件/HANDOFF_INDEX.md#改对一步后谁来查) · [RPF-680 产品检查和 Canonical 实际检出](https://github.com/MyKr-YSteinsK/runproof/issues/569)

[调查台](REFUND_DESK.md#不知道文件位置时先问什么)可查看各个问法能区分几份、遇到平局如何选。答复丢失后只读核对，拒答时没有打开候选。页面文件缺失时，启动命令指向程序文件检查，保留原件和原指纹。

[上一版 `2ceed6c0`](../history/MAINTENANCE_ARCHIVE.md#2027-01-01-从改版复测到交还原程序)的产品检查 2,582 项通过。Canonical 必需 987 项，982 项通过、5 项允许跳过。Runtime 和 RPF-89 必需缺口均为 0。旧目录用生成时的可信源码复算。未发布。

## 当前风险与下一阶段

**下一步优先检查第一次操作时能否看懂哪笔钱有变化、哪里仍需转人工。** 当前同场推演用两版固定策略，普通复测[支持独立接入](UPGRADE_ROADMAP.md#谁在给出改版答复)。首次使用者的实际操作仍待观察。RPF-74 的历史反例保留。

**模型调用暂停。** [新一组 24 条留言](UPGRADE_ROADMAP.md#接下来优先解决什么)中已核到 3 次调用，第 4 次响应未通过核对，用量未知，剩下 20 条未发。整组不评分，不补发。[历史模型调查](INVESTIGATION.md#如何判断-agent-的价值)与当前离线固定策略分开统计。
