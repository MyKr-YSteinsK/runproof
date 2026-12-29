# RunProof 当前状态

[第一次运行](REFUND_DESK.md) · [复测另一版](REFUND_RETEST.md) · [续查或复算](REFUND_DESK.md#把现场交给另一个人) · [查原案](REFUND_CASE.md) · [查配置](CONFIG_SAVE_CASE.md) · [阶段报告](STAGE_CLOSEOUT.md) · [RPF-661 rev-1](https://github.com/MyKr-YSteinsK/runproof/issues/550) · [下一阶段](UPGRADE_ROADMAP.md#接下来优先解决什么)

**第一次试，先看 25 元到底退了没有。** 在可信源码根目录运行 `python -E -S -B -X utf8 -m demo.refund_walk desk --new`。调查第 2 笔时先给第 1 笔，再给第 2 笔。退款已回滚，错件仍须追查。拒绝提供则不查账。[现场改选](REFUND_DESK.md) · [逐条复查交件路径](STAGE_CLOSEOUT.md#同一笔换交件)。

| 卡在哪里 | 怎么查 |
| --- | --- |
| 启动很久或浏览器无法核对文件 | 已保存的交接可在加载 SDK 时[另开终端只读核对](REFUND_DESK.md#启动中断后从哪里继续)。总览服务不可用时可单独试两项合成练习。浏览器无法计算指纹时，原件是否相符仍未知。 |
| 同事只能答一次 | 知道问哪一栏可[直接选](REFUND_DESK.md#申请人只能回答一次)。可问两项但只能挑一项，在第 3 笔勾渠道和窗口，让 [Agent 选](REFUND_DESK.md#只能答一次但能查好几项)。交给第二位保管人前要另征同意。 |
| 不确定是哪一笔 | 顾客有独立保存的申请号和批次，先用[顾客联](REFUND_DESK.md#顾客另存了申请号时)限定目标。仍要查[发起登记](REFUND_DESK.md#从交班话先定位申请)和两份原件。接班人可用 `--for-request` 再核对。[两笔都回滚也能认出错单](STAGE_CLOSEOUT.md#真登记也能指向另一笔)。 |
| 同名文件太多 | 有登记时[按登记补齐](REFUND_DESK.md#按登记补齐原件)。无登记可以[先问两句](REFUND_DESK.md#不知道文件位置时先问什么)。 |
| 能否告诉顾客钱已到账 | 第 1 笔、两份都在。依次选「入账了？」和「已到账？」，下载[双语核对单](REFUND_DESK.md#能告诉顾客钱到了吗)。退款账增加 25 元，顾客到账仍要找支付方。 |
| 需要换人或没收到回复 | 先[只读核对进度](REFUND_DESK.md#启动中断后从哪里继续)。[完整交接](REFUND_DESK.md#把现场交给另一个人)和独立指纹分开传。接班人先用 `desk-check`。新场可以[预备第一问](REFUND_DESK.md#开始前准备好第一问)。 |
| 换版后没重发，究竟是程序改好了还是材料变了 | 用 `python -E -S -B -X utf8 -m demo.refund_walk desk-review --new --retest` 看[补件前后两版怎么选](REFUND_REVIEW.md#补件前后各试两版)。已有整组目录用 `--from-review`。#03 和 #06 各有一项原调查待办。 |
| 收到 ConfigCenter 配置调查 | 点「核对 ConfigCenter 配置保存」，选「接收已有调查记录」。[另一个请求尚未返回时的操作](STAGE_CLOSEOUT.md#查找会话时能否打开配置收件) |

**单练如何选件。** `python -E -S -B -X utf8 -m demo.evidence_choice practice --cite` 第 10 题选「先核分歧，再开文件」，选 C1。[核对 A 的申请号](EVIDENCE_CHOICE.md#引的是原话理由就成立吗)。[两种方式都能选对 8 份](STAGE_CLOSEOUT.md#两份答卷有分歧时能向谁核对)，缺少原件时都会拿错。不加 `--cite`，可[比较第 3 题与第 4 题的同一份回执](EVIDENCE_CHOICE.md#同一份回执能回答什么)。另有[按位置取件](CLARIFY.md)、[取件工具](../../community/openjiuwen/EVIDENCE_REPLY.md#按登记取一份)、[归档登记对照](STAGE_CLOSEOUT.md#归档时多记一项能少读几份)和能[打成交班包](REFUND_TRANSFER.md)的[离线练习](REFUND_WALK.md)。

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

**过早复测会漏掉什么？** [现场复测](REFUND_RETEST.md)在 144 条合成路径里发现 24 次重发提议，均被拦。[按交件进度复测](STAGE_CLOSEOUT.md#为什么补件前没看出风险)，其中 21 次要等交件后才出现。整组对照使用离线固定策略。先前本机 openJiuwen 的 9 步实跑见[原交付](https://github.com/MyKr-YSteinsK/runproof/issues/549#issuecomment-8192181636)。下一步优先让[接入自己的程序](UPGRADE_ROADMAP.md#1-让接班人看清哪些请求仍需停手)也能保留完整对照。

[本次验收与远端检出](https://github.com/MyKr-YSteinsK/runproof/issues/550) · 上一版 [`823d0c25`](https://github.com/MyKr-YSteinsK/runproof/commit/823d0c2540cd02bb45bdc0e6acb1af4cefa33f38) 的[产品检查 2,375 项](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52561079474/job/162628174782)通过，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52561079477/job/162628175475) 两类必需缺口为 0。

**核对交接。** [按收到的材料选择复算入口](REFUND_DESK.md#把现场交给另一个人)。单条进度和完整交接的复算命令跟随界面或终端语言。整组复核指出指纹对不上的来件位置。答复前可看见是否允许另一位保管人沿用。`desk-study --question-range` 说明哪组样本导致两种选问法的结果有差异。独立配置示例可用 `--choose --explain` 查看为何选问、为何停手。[RPF-659 交付回执](https://github.com/MyKr-YSteinsK/runproof/issues/548#issuecomment-8188584706)

[按许可选一问的验收](https://github.com/MyKr-YSteinsK/runproof/issues/547#issuecomment-8183513458)保存了原件对照和连续换班结果。当次主线 [`da9c4e2174413d623dbbc8a1c13203addc3650da`](https://github.com/MyKr-YSteinsK/runproof/commit/da9c4e2174413d623dbbc8a1c13203addc3650da) 的[产品测试通过 2,355 项](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52506143882/job/162440164873)，[Canonical 两类缺口均为 0](https://github.com/MyKr-YSteinsK/runproof/actions/runs/52506143717/job/162440165364)。

[同一批原件两问能找对几份](STAGE_CLOSEOUT.md#两问能找对哪份原件)取决于标签和申请人答复。六份同名样本，固定两项最多定位四份，按答复选下一问定位六份。三份时两种都能找全。另见[模型取件](STAGE_CLOSEOUT.md#模型能帮助保管人找对原件吗)和[补齐后的人工待办](STAGE_CLOSEOUT.md#补齐后还要看什么)。

[六格固定回复](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为 0。[真实模型的历史提议](INVESTIGATION.md#如何判断-agent-的价值)与离线策略分开统计。[配置保存](SHIFT_HANDOFF.md#查漏单和跨包冲突)与[库存补查](STOCK_SITE_ACCEPTANCE.md)分别有离线对照。详细复查入口见[交接索引](../项目源文件/HANDOFF_INDEX.md)。

[两版退款账本与独立插件](STAGE_CLOSEOUT.md#两版退款账本与独立插件)在同一进程连续自动轮换超过 30 分钟。31 轮共执行 114 次 SDK 工具调用，另一目录重算 31 轮均相符，模型请求 0。旧批次跨包对账、同额错件和冲突补件见[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)。

[干净收件验证](STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)覆盖总数相同但名单换了一笔、原始字段定位和下载后复算。恢复流程的交付基线见 [#498](https://github.com/MyKr-YSteinsK/runproof/issues/498) 和[历史索引](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

**模型调用暂停。** 新一组 24 条留言的第 4 次响应未通过核对，用量未知。已核到 3 次，另 20 条未发送。整组不评分，不补发。已录制的旧题与直接确认路径可以继续离线复算。

[两份交班包](REFUND_TRANSFER.md#两份进度从哪里分开)可直接复算。第 2 步，一人查交易，另一人提议重发并被拦。建议只用分歧前的材料。本机用同一对六格交班包交替比较 5 轮，耗时中位数从 17.16 秒降至 10.52 秒，输出逐字节相同。

整组复核能找出所交记录的分歧，无法断定哪份最新。交班前仍要向负责人核实。签发人身份、交件完整性、第三方采用和真人首用仍需实证。作者自编题的收益不能外推。RPF-74 的历史反例保留。[验证办法与边界](UPGRADE_ROADMAP.md#接下来优先解决什么)
