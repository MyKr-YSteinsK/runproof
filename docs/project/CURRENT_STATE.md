# RunProof 当前状态

[第一次运行](REFUND_CASE.md) · [测一版新规则](REFUND_TRIAL.md) · [自己选下一步](INQUIRY_PRACTICE.md) · [换个场景查配置](CONFIG_SAVE_CASE.md) · [阶段报告](STAGE_CLOSEOUT.md) · [RPF-633 交付检查](https://github.com/MyKr-YSteinsK/runproof/issues/522) · [下一阶段](UPGRADE_ROADMAP.md#接下来优先解决什么)

**退款超时后，接班人能从同一笔请求一直查到财务原行。** 在可信源码根目录用普通 Python 执行 `python -E -S -B -X utf8 -m demo.refund_case start`。已有三格或六格则[接手原场](REFUND_CASE.md#接手原场)，不会再退款。第 C 格当时无法查账，即使后来有回执，仍保留停手决定。

[三场合成实验的 15 格](STAGE_CLOSEOUT.md#从同一场超时查到原行)全部换目录复算。10 格可核对回执，5 格已回滚，没有虚构流水。openJiuwen 六格拦下两次配置提议，退款重试 0。桌面浏览器连续轮换半小时，31 次换人练习均能核对、保存和重置。另对 15 份调查逐格核对 186 次离线下载。

## 当前能做什么

**只看见空回执就重发，会漏掉什么？** [用同一份原案试两条规则](REFUND_TRIAL.md#空回执能说明退款失败吗)。原卷 1,407 步交回的答案完全相同，补问后才发现 24 组危险提议，实际重发 0 次。[另一套规则](STAGE_CLOSEOUT.md#改了调查顺序以后)分 6 轮只需补答 42 题，逐笔核对与单独补答 207 题的处置相同。

**回归只测旧争议，会漏掉“回滚就重发”。** [离线试一版新规则](REFUND_TRIAL.md)。三格与六格的 1,407 步合为 81 题。故意写错的版本在此前有分歧的步骤上与按需规则完全一致，却在[144 种条件](STAGE_CLOSEOUT.md#旧规则都同意的步骤也会出错)中有 24 种提议重发，全部拦下。对同一份试卷，openJiuwen 工作流与独立 Node 程序交回的修正答卷逐字节相同。

**两次调查都停手，可能一次提议重发，另一次把回滚说成了记账。** [把两份问答放在一起](REFUND_CONTRAST.md)，先看双方拿到的材料，再看第一次选了不同动作的地方。可单独下载当时的问题，交给新程序重答。[864 对相同交件](STAGE_CLOSEOUT.md#两份都停手分歧在哪里)里，126 对最终收件和处置相同，行动却不一样。

**接手程序能自己决定问谁、查什么、何时停手。** [用原调查和独立指纹开始](REFUND_CONSULT.md)。逐步交文件能换人，连续问答能减少重复打开原案的等待。三格和六格的 [144 组对照](STAGE_CLOSEOUT.md#程序能否自己问对人)中，再问一轮多收齐 27 组，也多收 18 份无关来件。外部规则和按需规则得到相同结果，退款重发 0。

**收错文件后可以在同一笔上继续查。** [接第一批的工单](REFUND_RELAY.md)，第二批先拿到别笔记录，第三批只补正确事件文件。新六格 C 的[同名取件对照](STAGE_CLOSEOUT.md#收错原件后接着查)中，能取到的 6 种顺序均收齐，缺失和拒交时都保留缺口。SDK 和普通 Python 的 20 个交接文件完全一致。

**同一笔 15 元，账面和回执列表都相同，能否确认要看原件。** 运行 `python -E -S -B -X utf8 -m demo.compare_inquiries practice`。在 07、09、15 三种假设下分别做判断。浏览器与外部程序的 [1,408 条路线](STAGE_CLOSEOUT.md#下一次只读查询有什么价值)都能从原材料重算。在本机固定回复组中 openJiuwen 确实执行了 45 次读取和 22 次提议。本轮在线模型调用 0 次。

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

[六格固定回复](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为 0。[真实模型的历史提议](INVESTIGATION.md#如何判断-agent-的价值)与离线策略分开统计。[配置保存](SHIFT_HANDOFF.md#查漏单和跨包冲突)与[库存补查](STOCK_SITE_ACCEPTANCE.md)分别有离线对照。详细复查入口见[交接索引](../项目源文件/HANDOFF_INDEX.md)。

[两版退款账本与独立插件](STAGE_CLOSEOUT.md#两版退款账本与独立插件)在同一进程连续自动轮换超过 30 分钟。31 轮共执行 114 次 SDK 工具调用，另一目录重算 31 轮均相符，模型请求 0。旧批次跨包对账、同额错件和冲突补件见[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)。

[干净收件验证](STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)覆盖总数相同但名单换了一笔、原始字段定位和下载后复算。恢复流程的交付基线见 [#498](https://github.com/MyKr-YSteinsK/runproof/issues/498) 和[历史索引](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

本轮只验证了合成案和规则程序。每份问题都可核对，仍不能证明保管人身份或材料全部交齐。[中途换人](REFUND_TRIAL.md#调查顺序变了怎样接着问)可从原案、上一轮目录与独立指纹接续。下一步核对两份先前答案相同、后续选择不同的记录，定位最早受影响的条件，检查能否仅向助手提供需要复查的位置。语言模型相对规则的收益、真实使用者第一次操作和第三方采用仍需实证。RPF-74 的历史反例保留。[验证办法与边界](UPGRADE_ROADMAP.md#接下来优先解决什么)
