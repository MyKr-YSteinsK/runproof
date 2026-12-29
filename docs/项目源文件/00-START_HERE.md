# 接手 RunProof

退款请求超时，最危险的操作是没查清就再退一次。先查收据，再看当时能否继续。另一位维护者可以拿到原件，离线检查判断是否成立。

## 先看什么

**刚接手本阶段，先看[这笔 25 元退款](../project/STAGE_CLOSEOUT.md#换版后没有重发能说明什么)。** 拿到完整交接后，可以[换另一版 Agent 试同一笔](../project/REFUND_RETEST.md#在网页试一次)。已经有两套答卷，直接按[证据索引](HANDOFF_INDEX.md#用接入方的实际回答复核)核对。后续候选按[风险、接手和独立接入](../project/UPGRADE_ROADMAP.md#下一轮先验哪三件事)排序。

评审从[源码运行与结果对照](../project/COMPETITION_REHEARSAL.md#从源码复现)开始。三笔会话可[核对两张表和流水一起抄错的回执](../project/REFUND_TRACE.md)。交班时只知道金额，先按[原工单定位](../project/REFUND_ORIGIN.md#不记得第几笔时怎么接手)。查[社区资产与修复](../../community/openjiuwen/ECOSYSTEM.md)，或按[交接索引](HANDOFF_INDEX.md#连续运行与社区工具)定位连续运行和独立核验原件。

| 你要做的事 | 从这里开始 | 核对到什么程度 |
| --- | --- | --- |
| 第一次体验或接手原场 | [同一笔退款](../project/REFUND_CASE.md) · [交接文件](HANDOFF_INDEX.md#一笔退款的整份调查) | 先看当时的决定，再交原件、查财务、换人复算。 |
| 保存后颜色又变回去了 | [第 3 版横幅](../project/CONFIG_SAVE_CASE.md) · [原件与复算](HANDOFF_INDEX.md#一笔保存和后来的版本) | 改一个选项，分清原请求是否提交、采集时内容和何时该停。 |
| 让另一套程序核对原件 | [三批配置文件](../../community/openjiuwen/EVIDENCE_HANDOVER.md) · [按单补件](../../community/openjiuwen/EVIDENCE_REPLY.md) · [换人复算](HANDOFF_INDEX.md#其他项目的原件和补件单) | 保管人可单独挑出允许交的原件，接收人发现重复、迟到和漏列。 |
| 收到几份同名附件 | [原工单和事件文件](../project/REFUND_COLLECTION.md) · [证据位置](HANDOFF_INDEX.md#一次补问与原始附件) | 按发起登记找齐两件，保留错件与原来的停手。 |
| 整份交接与原退款 | [原会话和三份财务材料](../project/REFUND_TRACE.md) · [证据位置](HANDOFF_INDEX.md#原退款与整份财务交接) | 回执属于哪笔，审批是否足额，当时是否已经知道。 |
| 两人从同一次调查分头收件 | [合并对照](../../community/openjiuwen/REFUND_COMBINED.md) · [证据位置](HANDOFF_INDEX.md#两人分开收到的原件) | 两边合计都是 50 元，按回执号查出两版共 5 行请求号不符。 |
| 接手续查旧表、本期表和财务流水 | [分次收件](../../community/openjiuwen/REFUND_PROGRESS.md) · [进度与原件](HANDOFF_INDEX.md#分次补交退款原件) | 只收最初要求的材料，查出收齐后仍超出审批的 1 分。 |
| 查旧表少一笔的原因 | [财务流水与导出截止位置](../../community/openjiuwen/REFUND_CUTOFF.md) · [复核原件](HANDOFF_INDEX.md#财务流水与导出时点) | 同一份原表，改变上次已记录的通知范围，找出漏行、共同错配和审批差额。 |
| 从一句交班话确定要查的退款 | [网页或终端补问](../project/REFUND_QUESTION.md) · [选单对照](../project/STAGE_CLOSEOUT.md#同一句交班话会指向哪笔退款) | 转述、工具建议和独立登记分开，查到原工单再看当时能否确认。 |
| 交接同一场会话的退款 | [整批核对](../project/REFUND_BATCH.md) · [收件人复算](../project/REFUND_BATCH.md#换人复算整批) | 分清漏交、缺一版和两版都用错回执。按原请求定位。 |
| 拿两次退款导出查账 | [让 openJiuwen 连续核对](RUNBOOK.md#连续核对两版退款账本) · [普通 Python 复算](../../community/openjiuwen/REFUND_REVIEW.md) | 本期逐笔相符，旧表却多出 1 分。拿走旧表再补回，确认两轮判断各有依据。 |
| 看一次主动调查 | [同额错单与补件](../project/INVESTIGATION.md) | 同一资料，分别查看模型提议、规则核验和交接。网页回放不调用模型。 |
| 交接多笔调查 | [多笔交接与独立填表](../project/SHIFT_HANDOFF.md) | 补件后核对待查名单为什么变化。按位置取回两份相反记录，复查下一位维护者的依据。 |
| 手里有好几包材料 | [查漏单与跨包冲突](../project/SHIFT_HANDOFF.md#查漏单和跨包冲突) · [补查回滚警示](../project/SHIFT_HANDOFF.md#找出两笔一分钱差额) | 核对哪些文件从未登记，哪些还没收到。指出两笔 1 分钱差额，再查没报警的业务待办。 |
| 第一次看作品 | [三格离线页](../../demo/rpf-133/index.html) · [自己试判六题](RUNBOOK.md#先做六题再核对建议) | 看懂为什么 C 格当时应停手，后来查到收据也不能改写当时的处置。 |
| 拿到别人的文件 | [按手中材料找核验方法](HANDOFF_INDEX.md#收到保存文件时) | 区分原件不符、读回缺失、确有变更和仍需人工的请求。 |
| 从新终端跑一次 | [选用已安装的 Python](RUNBOOK.md#环境) · [配置保存练习](RUNBOOK.md#第一次复核配置保存) | 两组最后的快照相同，第一次读回相反。复核退出 2，继续停写。 |
| 接着开发 | [根规则](../../AGENTS.md) · [当前状态](../project/CURRENT_STATE.md) · [阶段报告](../project/STAGE_CLOSEOUT.md) | 实查工作区和主线，找出最新有效结果、当前 Issue 及下一个能区分原因的检查。 |
| 查证据或旧结论 | [阶段索引](HANDOFF_INDEX.md#阶段资料与压缩包) · [历史快照](../history/MAINTENANCE_ARCHIVE.md) | 对上任务、提交、实际受检版本和原件。 |
| 审查方向 | [产品合同](../project/PROJECT_BRIEF.md) · [决定](../project/DECISIONS.md) · [待选项](UPGRADE_REVIEW.md) | 区分已完成的能力、候选路线和需要所有者决定的范围。 |

## 同步 GPT Project

ChatGPT Project 用于资料和历史查询。执行工作留在唯一的 Codex Local 主线。需要更新资料时，从同一个已确认的提交取得本页、[背景](PROJECT_CONTEXT.md)、[参考说明](PROJECT_INSTRUCTIONS.md)、当前状态、阶段报告、运行手册和接手索引。核对版本、路径和摘要。引用历史试验时保留它自己的源码和运行身份。

本机启用的指令和技能以当前安装及会话为准。旧副本仅作[历史对照](../history/MAINTENANCE_ARCHIVE.md#2026-12-20-交接整理)。本机证据、用户个人配置和未提交改动不随公开仓库同步。
