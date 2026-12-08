# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-259 在本机调查页接入 ConfigCenter 保存核验，按原请求号核对已保全的文件和摘要，展示版本与待人工原因。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #148](https://github.com/MyKr-YSteinsK/runproof/issues/148)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。源码启动的本机调查页和离线命令均可按原请求号核对原意图及快照的摘要。调查页分别展示保存前、原请求保存和快照采集时的版本，证据不足时显示待人工原因。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-259 实现提交为 `ae8550cf8465f36e7eeca5e826d96471107a20f4`。源码启动的网页使用本机文件核验器，继续保留现有调查命令。浏览器、原件摘要、独立复核及最终主线对账见 `.local/rpf-259/delivery.json`。openJiuwen 的单次发送和拒发证据仍可从 `.local/rpf-258/delivery.json` 复查。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/ae8550cf8465f36e7eeca5e826d96471107a20f4)

- **本机验收。** 102 项 Python、164 项 Web、6 项 Node、12 项 Edge 回归通过。Edge 中八组保全 H2/MySQL 文件的结论与停服务后重跑的终端结果一致，文件原字节和修改时间一致。覆盖原保存 v2、采集时 v3、回滚、缺回执、缺快照、错配、错摘要和切换后的迟到回复。Provider 和外部浏览器请求均为 0。
- **产品 CI。** 实现提交的 505 项通过，含 322 项 Python、164 项 Web、12 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志复查了实际提交和四项新增回归。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48117629069/job/147659232159)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同次尝试及同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48117629206/job/147659233597)

## 当前风险与下一阶段

配置保存的请求号、文件、摘要仍需从可信渠道交接。下一批可把请求号和成对摘要整理成可复制的交接说明，接收方按说明选择原件，并核对同一请求在补齐证据前后的结果。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
