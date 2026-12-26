# RunProof 竞赛与集成评审

2026-12-27 · 按[四项评审问题和后续验证](../project/UPGRADE_ROADMAP.md#从评审问题检查作品)安排开发。[31 笔同额退款](../project/STAGE_CLOSEOUT.md#从原工单确定要查哪笔退款)验证了用独立依据找回原件。下一项重点是衡量 Agent 从交班描述中找出可信线索、向正确的人补问的效果。下列旧日程仅供追溯。交付时间已有调整，确切截止以当前门户或正式通知为准。

2026-12-23 · [本轮复核](../project/STAGE_CLOSEOUT.md#2026-12-23-赛前工程复核)覆盖连续运行、漏件追查、回执对账与两项上游修复。[上架与待审分开记录](../../community/openjiuwen/ECOSYSTEM.md)。按[官方 DEMO 开发说明](https://developer.huaweicloud.com/competition/information/1300000328/html5)核对，源码可交个人完整 GitHub 仓库地址，作品包仍需演示视频、答辩 PPT、技术方案和部署说明。建议单列生态说明。公开页面列出的提交日为 2026 年 12 月 27 日，队伍资格和后台是否收件以实际登录页为准。

2026-12-20 · 优先让评委独立核对一笔操作。相同的超时报错可能来自已经提交、确定回滚和仍然未知的三种业务结果。让 openJiuwen 提出下一步，Controller 按可信读回裁决，接手人从同一批原件复核。竞赛目标和授权范围见 [D-032](../project/DECISIONS.md#d-032竞赛优先与阶段收口)。工程交付以[当前状态](../project/CURRENT_STATE.md)为准。

## 1. 服务什么人

维护退款、发货、配置等写入型工具的人，既要在故障当时决定能否继续，也要在更换 Agent 后判断同样的错误会不会重现。给评委一份合成事故和一份可重复的对照，能分别检验决策、实现与复用能力。[现场核验](../project/STAGE_CLOSEOUT.md#三分钟讲解)

## 参赛执行计划

| 要证明的能力 | 已有证据 | 当前限制 |
| --- | --- | --- |
| 超时时能拦住不安全的下一步 | [openJiuwen 六格](RUNBOOK.md#openjiuwen-复赛对照演练)同一初始条件下拦下两次错误配置提议，退款重试为零。 | 固定回复和合成业务。 |
| 别人的程序能把同额错单交给 Agent 吗 | [外部程序生成两张表](../../community/openjiuwen/REFUND_REVIEW.md#换成外部项目的导出)。交换请求号后两单合计都对，逐笔匹配和跨版核对仍要求停手。 | 已核对合成导出，实际财务系统的来源和签发权限需单独验证。 |
| 适用于运维人员接手的配置保存 | [真实受控采证](RUNBOOK.md#核对-configcenter-的三种处置)与[十份文件的练习](RUNBOOK.md#第一次复核配置保存)分别复核。 | 已验证的隔离场景和离线记录有明确来源。正式业务接入需另评。 |
| 发现共同误判和升级后的新风险 | [缺批对照](RUNBOOK.md#核对五路回复)显示五个工具可能一起漏报。[跨业务复测](RUNBOOK.md#一条命令重现风险转移)说明相同总分下错误可能转移。 | 原件只能支持已核对的输入范围，固定规则不代表模型能力。 |
| 给社区提供可复用的工具 | [公开问题](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366)包含 WorkSwarm 本地识别差异。另有[独立复核候选](RUNBOOK.md#多数意见会带来哪些重试)留在本机。 | 问题提交、修复合入、资产上架和评委认定各看实际回执。 |

### 待核实的赛事条件

以下按 12 月 13 日与 19 日已保存的[核对记录](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/UPGRADE_REVIEW.md)列出。组委会后续变动、账号资格、实际上传限制和提交状态仍以赛事平台或正式通知为准。

**2026-12-13 核对[官网 DEMO 开发说明](https://developer.huaweicloud.com/competition/information/1300000328/html5)**。当时页头列 2027-01-31，第七节列 2026-12-27。两项旧日期都不再用于排期。实际截止、上传次数和总容量待当期门户或组委会确认。旧 FAQ 的三分钟仍可用作内部讲解目标。按第四节准备可运行入口与部署说明、技术方案、答辩 PPT 和带解说或字幕的 MP4（至少 1080p，最多 5 分钟、500 MB）。源码给个人 GitHub 或 AtomGit 仓库地址，不把源码装进参赛 ZIP。视频大小和提交包上限分开核对。

第五节建议应用价值和技术各 30 分，生态使用和生态贡献各 20 分。优先让评委实际输入一笔请求，看到 Agent 提议、工具调用、独立查证及最后处置。第二节要求核心功能至少稳定运行 30 分钟。只反复打开保存的报告，无法证明交互过程可靠。生态贡献应能被别人单独调用和复现。未上线的成果可先提供代码、配置、文档或 PR 等阶段证据，最终认定由评委决定。

按 FAQ Q40 及团队收到的答疑，除官方组件外，其他开源项目占比上限按有效代码量理解。核对 30% 时要区分原有工程、本次自主实现和第三方来源，单看仓库总行数无法确认。通用渲染和辅助库是否计入仍待明确。允许二次开发也要注明改动和来源。见[来源与用途](../project/COMPETITION_REHEARSAL.md)。

12 月 19 日的[官网记录](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/UPGRADE_REVIEW.md)仍有两个不同的日期。12 月 21 日冻结曾是内部建议，未据此冻结或投递。公开材料须逐项对上最终选定的源码和同场记录。未经所有者确认，独立候选保留在本机。先前的[日期和材料清单](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/UPGRADE_REVIEW.md#参赛执行计划)与[历史演练](../project/COMPETITION_REHEARSAL.md)供追溯。

## 2. 能力取舍

保留 Reference/openJiuwen 共用的故障、裁决和复核入口，继续使用当前 Web 与工程底座。全量迁移到单 Python 服务、通用适配器重构和扩充框架待两类真实使用路径出现共同阻碍后再评审。赛前修复以可见操作阻塞和当前竞赛完成条件为依据。 [项目边界](../project/PROJECT_BRIEF.md)

## 3. 外部 Agent 接入

| 入口 | 已核实的范围 | 继续投入的条件 |
| --- | --- | --- |
| openJiuwen、Pydantic AI 与 LangGraph | 三套 SDK 已用固定策略运行过[同一组两轮练习](RUNBOOK.md#用一个框架完成两轮)。LangGraph 1.3.2 能在发现人工待办时[暂停并记录交接](RUNBOOK.md#让-langgraph-把证据不足的请求交给人工)。 | 新宿主需要回答一个既有对照无法排除的问题。优先复用同一核验器。 |
| JiuwenSwarm 和 WorkSwarm | [批量核对](RUNBOOK.md#在-jiuwenswarm-里复核同一批请求)、[桌面导入与搬迁](RUNBOOK.md#搬迁后核对-workswarm-连接)有合成记录。保留同一任务即时重连的失败。 | 新机器或另一个宿主的行为要有独立验收和边界。 |
| 其他 MCP 宿主 | [现有只读工具](../../integrations/jiuwenswarm/README.md)可供评估。 | 如确有新增用途，先验证宿主能绑定所选原件，错请求、改文件或越权均不得给出已核准结果。 |

## 4. ConfigCenter 集成候选

已核对的 ConfigCenter 提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 支持版本前提与同事务的业务记录、历史和写入回执。RPF-252 已用取自 CI 的 Server JAR 读取合成 H2 配置，RPF-257 实跑隔离 MySQL 只读采证，RPF-258 使用该 JAR 跑过固定回复的真实 openJiuwen 提议、单次保存、丢回复和原回执核对。RPF-281 核对原请求正文产生的意图摘要。正式远端接入及生产范围仍需逐项确认。 [回执合同](https://github.com/MyKr-YSteinsK/config-center/blob/74dd7ef0b5f7f9cca46ac4541138170ecc0dae08/docs/project/WRITE_RECEIPTS.md) · [实际核验命令](RUNBOOK.md#核对一次-configcenter-保存)

### ConfigCenter 单笔配置保存的回执方案

在已授权的独占合成 app/env/key 中固定初始版本、请求号、原意图摘要与目标身份。Agent 记录提议，Controller 在原操作目录独占登记发送，Authority 用只读事务查对应回执、历史与当前版本。保存的原件交普通 Python 复核。每次确认发送、回滚和转人工有独立记录，未知效果按原请求只读核对。另起真实实例或改服务协议前，需要确认版本、权限、实验预算与回滚路径。 [首次受控写入](https://github.com/MyKr-YSteinsK/runproof/issues/147)

| 场景 | 证据与通过条件 |
| --- | --- |
| 提交，回复丢失 | 同一个请求有唯一成功回执、一次版本增长及该版本的历史。只读核对不会发起新的写入。 |
| 确认回滚 | 有可归因的事务闭合和可信状态证据，已知无在途写入。记录未生效并结案。 |
| 缺回执、读回超时、错库、错请求或同号不同意图 | 明确未确认原因，保留原请求并停止继续写入。用同值的另一次操作作为负对照。 |
| 后续独立保存 | 原动作与后来的版本分别显示。原请求结果仍由原回执与历史支持。 |

继续投入跨仓联动的依据是一个接手者能看懂并从原件复核，且同一套流程能稳定演示对照。确需面向远端的只读服务时，再评估调用方身份、app/env 权限、可用性和脱敏。竞赛现场优先复用既有本机只读采集。 [最初回执方案](https://github.com/MyKr-YSteinsK/runproof/issues/143) · [上版评审](https://github.com/MyKr-YSteinsK/runproof/blob/ce50f2717761bbdd9b67c01fc9276733fa153362/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/UPGRADE_REVIEW.md)
