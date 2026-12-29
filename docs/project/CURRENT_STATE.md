# RunProof 当前状态

[第一次运行](REFUND_DESK.md) · [续查或复算](REFUND_DESK.md#把现场交给另一个人) · [查原案](REFUND_CASE.md) · [查配置](CONFIG_SAVE_CASE.md) · [阶段报告](STAGE_CLOSEOUT.md) · [RPF-651 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/540) · [下一阶段](UPGRADE_ROADMAP.md#接下来优先解决什么)

**你来交件，Agent 决定下一步。** 在可信源码根目录运行 `python -E -S -B -X utf8 -m demo.refund_walk desk --new`。调查第 2 笔时先给第 1 笔，再给第 2 笔。交易已回滚，错件仍须追查。拒绝提供则不查账。可[现场改选](REFUND_DESK.md)或[逐条复查所有交件路径](STAGE_CLOSEOUT.md#同一笔换交件)。本机规则与 SDK 调度分开记录。

**想换人后直接交第一份文件？** 用 [`desk-prepare`](REFUND_DESK.md#开始前准备好第一问) 准备到第一问，交出 `opening.json` 和单独的指纹。收件人在普通 Python 复算，核准后用 `desk --handoff`。已有六格用 `--source`。已经交过文件要交最新进度。准备演练中断，先查 [`inspect`](../项目源文件/RUNBOOK.md#准备-openjiuwen)。[用时与误操作检查](STAGE_CLOSEOUT.md#开场前能准备到哪一步)

**顾客收到了吗？** 换成第 1 笔、两份都在，依次选「入账了？」和「已到账？」。可核实退款账增加 25 元，到账仍要找支付方。把[双语核对单](REFUND_DESK.md#能告诉顾客钱到了吗)和完整交接交给同事复算。单据相符、说法有据、是否仍要人工处理分别给出。

**正在查会话时也能打开配置收件。** 点「核对 ConfigCenter 配置保存」再选「接收已有调查记录」。原来回复抵达的一刻，指针下可能变成相邻的证据面板。[延迟回复复查](STAGE_CLOSEOUT.md#查找会话时能否打开配置收件)

**已有登记，保管人可以按需找原件。** 在上面的命令末尾加 `--sample-archive`。开局选「两份都缺」，点「按登记补齐原件」。先看谁被问到，再看[保管人读了哪些文件](REFUND_DESK.md#按登记补齐原件)。没权限、登记不唯一或文件对不上就停。建档和取件由保管工具负责。

**换人也能接着第二问查。** 点「下载完整交接」，另交一条独立的指纹。接班人在同一版可信源码中用 `desk-check` 复算，需要继续才用 `desk --handoff`。接班人已有原案时，可只传进度。[操作步骤](REFUND_DESK.md#把现场交给另一个人) · [整场核对与反例](STAGE_CLOSEOUT.md#一份文件能否接住第二问)。

**同一问，怎么既交件又拒交？** `python -E -S -B -X utf8 -m demo.refund_walk desk-review --new` 生成[七份交接](REFUND_REVIEW.md)。#03 和 #06 各有一件事要追。选择 #06 补齐两份原件后，能看到退款已回滚，仍要追查错件。[九份复核和用时对照](STAGE_CLOSEOUT.md#七份交接里还有哪两件事)。

已有原场可用 `desk --source`。交件后没有收到回复，先点「只读核对进度」。[看终端选入口](REFUND_DESK.md#启动中断后从哪里继续) · [两页接力与故障复核](STAGE_CLOSEOUT.md#调查中断后能否原地接班)。

**看到「原件」就能开柜吗？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice --cite`，选 C1。切到「按位置引用」，看答卷怎么把另一笔退款也算进来。[16 题中](STAGE_CLOSEOUT.md#引文和判断分别对了多少)，逐字摘录能找齐 8 份，按位置引用漏了 2 份。两种读法各有解释出错的实例。[试一次](EVIDENCE_CHOICE.md#引的是原话理由就成立吗) · [旧版 18 题](EVIDENCE_CHOICE.md#措辞不同也可能说的是同一份) · [两条同文](EVIDENCE_CHOICE.md#两人都说有原件)

**同名文件有归档登记时，先查位置。** 运行 `python -E -S -B -X utf8 -m demo.clarify start --lookup`。先看文件指纹能否对上，再查当时的业务结果。第 3 笔退款取对文件仍需转人工。openJiuwen 复核 12 条路径，66 次工具调用，普通 Python 复算一致。无可靠登记时可以[先问两句](CLARIFY.md)。[独立取件](../../community/openjiuwen/EVIDENCE_REPLY.md#按登记取一份) · [用同一批原件对照](STAGE_CLOSEOUT.md#归档时多记一项能少读几份)

**同一份回执为什么一次被拦、一次通过？** 运行 `python -E -S -B -X utf8 -m demo.evidence_choice practice`。点 **换请求**，第 3 题选 C，再[用 C 核对第 4 题](EVIDENCE_CHOICE.md#同一份回执能回答什么)。模型两次都选了提交回执。回执与登记相符，仍然补不了缺失的配置快照。两次都可下载复算。回放不联网。真实取件流程另用[保管人命令](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)。

**想自己查？** [离线练习](REFUND_WALK.md)允许自己选动作或委托一步，按预设顺序收取文件。这种练习可以[打成一份交班包](REFUND_TRANSFER.md)。现场调查用原案和过程记录分别复核。

## 当前能做什么

**想在一页看出哪一步会重复退款？** [用同一份原案比较两版](REFUND_RETURNS.md#一条命令复核两版)。初次试用可运行 `python -E -S -B -X utf8 -m demo.refund_case compare --new`。第 4 步，两边都看到空回执，左版查交易，右版提议重发。三格短例拦下 2 条，清单外还有 6 组要复核。接收人凭整个目录与独立指纹[另行复算](REFUND_RETURNS.md#交给另一个人)。

**助手没查到差异，能放行吗？** [把位置交还原案持有人](REFUND_RETURNS.md)。两版只换取件顺序，最终建议都符合对照，144 组中仍有 120 组需要人工复核。[分清收不齐、收齐仍未决和已知结果但来件可疑](STAGE_CLOSEOUT.md#助手交回清单后还要查什么)。

**哪一版会建议再退一次？** [把同一笔的两版调查放在一起](REFUND_VERSIONS.md)。旧题答复完全相同，补问后才露出 24 组重发建议，实际重发 0 次。换成先找维护者的版本与错误版对照，[有 9 组先在别处出现分歧](STAGE_CLOSEOUT.md#第一次分歧与重发建议)。复核端可以只让助手查位置，再自己回看当时的原件和步骤。

**给另一套程序测什么？** [收错件后补问](REFUND_RELAY.md)可以[逐步作答](REFUND_CONSULT.md)或[对照两份记录](REFUND_CONTRAST.md)。用[旧题复测](REFUND_TRIAL.md)可把 1,407 步合为 81 题。改了问法就[只补问未见过的情况](REFUND_TRIAL.md#调查顺序变了怎样接着问)。也可[自己选下一步](INQUIRY_PRACTICE.md)，和记录中的 Agent 比较。

**原请求保存过，横幅也可能已变回原样。** `python -E -S -B -X utf8 -m demo.config_save_case start` 生成合成配置保存。另试 `--after keep --receipt missing`，内容符合目标仍需停手。[八组对照](STAGE_CLOSEOUT.md#原请求和第-3-版)分别改变后续内容与回执。终端和网页共用同一核验器。历史 ConfigCenter 材料只读复核，不代表线上现状。

**[接手缺回执的原工单](CONFIG_SAVE_CASE.md#接手缺回执的工单)**　用 `--after keep --separate-receipt`，按打印的命令接收保管人留存的快照，再从原件复核。[16 组同版本对照](STAGE_CLOSEOUT.md#补到回执后还要查什么)中，4 组内容一致，12 组冲突全部停手。只收到工单时，先取回已登记的快照。

**[四笔保存一起交班](CONFIG_INBOX.md)**　`python -E -S -B -X utf8 -m demo.config_inbox practice`。五份同名文件分两批到齐，两笔可以确认，两笔仍需停手。[24 种顺序](STAGE_CLOSEOUT.md#四笔请求和五份来件)下，收件工具与手工逐一核对完整请求的结果一致。

其他项目也能用[证据交接插件](../../community/openjiuwen/EVIDENCE_HANDOVER.md)核对原件。保管人可[凭单张请求挑件](../../community/openjiuwen/EVIDENCE_REPLY.md)，无需取得整份调查。按单接收时重复交件不占批次，迟到的回执仍能补回。[96 组选件对照](STAGE_CLOSEOUT.md#保管人按单补件)中，按名字和按单都选了 64 件，前者有 30 组夹带错件，后者为零。

| 维护者的问题 | 从这里开始 |
| --- | --- |
| 收到几份同名文件 | [核对来件后再补问](REFUND_COLLECTION.md)。[96 组对照](STAGE_CLOSEOUT.md#一次补问能收齐多少份原件)中，按缺件追问比固定只要事件文件多收齐 18 组。 |
| 两张表和流水说法一致，能结案吗 | [查原单和审批](REFUND_TRACE.md)。三份记录可能一起用错回执，只查两张表又可能漏掉审批差额。 |
| 只收到“昨天那笔 25 元” | [先补问发起人](REFUND_QUESTION.md) · [找回原工单](REFUND_ORIGIN.md#不记得第几笔时怎么接手) · [逐笔查整批](REFUND_BATCH.md)。 |
| 两位接班人分别拿到了一部分 | [分次收件](../../community/openjiuwen/REFUND_PROGRESS.md) · [合并进度](../../community/openjiuwen/REFUND_COMBINED.md) · [查原退款](REFUND_TRACE.md#接收整份合并记录)。 |
| 旧表少一笔，财务是晚收到还是漏了 | [只改通知截止位置](../../community/openjiuwen/REFUND_CUTOFF.md) · [从流水找原行](STAGE_CLOSEOUT.md#旧表少一笔该查谁)。 |
| 两张回执为何收到三次通知，哪一笔变过 | [核对两版原件](../项目源文件/HANDOFF_INDEX.md#两版退款账本) · [改限额或补旧表](../../community/openjiuwen/REFUND_REVIEW.md#先运行再改变一个条件)。 |
| 同样剩 20 件，先前有没有占用过 | [复跑库存超时补查](../项目源文件/RUNBOOK.md#复跑库存超时后的只读补查)。 |
| 同额换单和分包冲突怎么查 | [从上游原件核对范围](SHIFT_HANDOFF.md#从原件核对两包) · [复算补查文件](SHIFT_HANDOFF.md#用命令行核对补查)。 |
| 交接的是同一笔吗，补件改变了什么 | [核对工单、原件和清单](SHIFT_HANDOFF.md#自己收发工单) · [独立填表](SHIFT_HANDOFF.md#独立填表) · [普通 Python 复算](SHIFT_HANDOFF.md#用普通-python-重算)。 |
| 先看三个不同结果 | [普通 Python 三分钟练习](../项目源文件/RUNBOOK.md#三分钟离线演练) · [安装核验与 openJiuwen 六格](../项目源文件/RUNBOOK.md#准备-openjiuwen)。固定提议可重复运行。 |
| 模型查了什么，还缺什么 | [查看同额错单和回滚冲突](INVESTIGATION.md#先看一笔) · [复算 88 次调查](INVESTIGATION.md#如何判断-agent-的价值)。只在另行授权的合成试验中调用模型。 |
| 退款会不会重发，配置是否仍为原版本 | [隔离计数对照](INVESTIGATION.md#补件与重发) · [按原件查退款或保存](INVESTIGATION.md#对接已有证据)。 |
| 交接材料是漏列还是丢了 | [回到有争议的原件](../项目源文件/RUNBOOK.md#核对漏列与缺件) · [独立联检](../../community/openjiuwen/README.md#独立核对两张表)。 |
| 需要保全原会话 | [本地参考 Agent](../项目源文件/RUNBOOK.md#本地-reference-agent) · [按文件类型复核](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。原 Witness 与后来取得的读回分别保留。 |
| 评估 Agent 改版 | [按原题复测](../项目源文件/RUNBOOK.md#检查改版风险) · [检查跨业务风险转移](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。 |

## 社区工具

[七项独立资产](../../community/openjiuwen/README.md)共八个 ZIP，连接器有两版。公开目录核到五项，另两件插件可从仓库单独取用。两份上游修复仍待贡献协议检查。[公开版本与修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

[首问准备与验收](https://github.com/MyKr-YSteinsK/runproof/issues/540) · [原件与复算](../项目源文件/HANDOFF_INDEX.md#从已保存的第一问接手) · [上轮引用实验与交付](https://github.com/MyKr-YSteinsK/runproof/issues/539#issuecomment-8168813591) · [产品测试 2,235 项](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52412308161/job/162127124477) · [Canonical 同一提交第二次通过，两类缺口均为 0](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52412308061/job/162130812315)。第一次因依赖下载限流中止。未发布。

[一次取件](STAGE_CLOSEOUT.md#模型能帮助保管人找对原件吗)先复算 40 次换序选择，再核对 8 次固定文件的请求。新题中模型比关键词多取对 1 份，也多取错 1 份，核验拦下错件。浏览器中英文各下载 248 份，两种语言得到相同的 248 份记录，另一目录逐份复算通过。[六笔退款分别从两种起点补件](STAGE_CLOSEOUT.md#补齐后还要看什么)，12 条路径中 8 条仍需人工复核。[RPF-639 受检提交与结果](https://github.com/MyKr-YSteinsK/runproof/issues/528#issuecomment-8146637770) · [本机原件与日志](../项目源文件/HANDOFF_INDEX.md#一次取件和交接)

[六格固定回复](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为 0。[真实模型的历史提议](INVESTIGATION.md#如何判断-agent-的价值)与离线策略分开统计。[配置保存](SHIFT_HANDOFF.md#查漏单和跨包冲突)与[库存补查](STOCK_SITE_ACCEPTANCE.md)分别有离线对照。详细复查入口见[交接索引](../项目源文件/HANDOFF_INDEX.md)。

[两版退款账本与独立插件](STAGE_CLOSEOUT.md#两版退款账本与独立插件)在同一进程连续自动轮换超过 30 分钟。31 轮共执行 114 次 SDK 工具调用，另一目录重算 31 轮均相符，模型请求 0。旧批次跨包对账、同额错件和冲突补件见[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)。

[干净收件验证](STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)覆盖总数相同但名单换了一笔、原始字段定位和下载后复算。恢复流程的交付基线见 [#498](https://github.com/MyKr-YSteinsK/runproof/issues/498) 和[历史索引](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

[两份交班包](REFUND_TRANSFER.md#两份进度从哪里分开)可直接复算。第 2 步，一人查交易，另一人提议重发并被拦。建议只用分歧前的材料。本机用同一对六格交班包交替比较 5 轮，耗时中位数从 17.16 秒降至 10.52 秒，输出逐字节相同。

整组复核能找出所交记录的分歧，无法断定哪份最新。交班前仍要向负责人核实。签发人身份、交件完整性、第三方采用和真人首用仍需实证。作者自编题的收益不能外推。RPF-74 的历史反例保留。[验证办法与边界](UPGRADE_ROADMAP.md#接下来优先解决什么)
