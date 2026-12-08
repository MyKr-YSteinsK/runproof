# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-261 让终端直接读取 ConfigCenter 网页复制的交接说明。接手人可在服务关闭后复核原件、比较补充快照，并将重算后的说明交回网页。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #150](https://github.com/MyKr-YSteinsK/runproof/issues/150)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。网页和终端可读写同一份交接说明，以原请求号和固定文件摘要复核原件，加入补充快照后分别展示实际结论。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-261 实现提交为 `3fc08d7f96766ba066b9b0bfef5cf35249bef809`。新增终端交接入口沿用原核验器，校验交接结论后才核对补件。实际命令、退出码和主线对账见 `.local/rpf-261/delivery.json`。网页复制、接收与对照见 `.local/rpf-260/delivery.json`，openJiuwen 单次发送和拒发证据见 `.local/rpf-258/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/3fc08d7f96766ba066b9b0bfef5cf35249bef809)

- **本机验收。** 24 项 Python 和 1 项聚焦 Edge 回归通过。四组保全 H2/MySQL 说明及原件在服务关闭后运行 21 条命令，核对补件、原快照、错库、错请求、错摘要、缺原件和改结论。原件字节及时间一致。终端生成的 v1 说明与网页复制的字段和字节一致，离线审计及 Provider 0 通过。
- **产品 CI。** 实现提交的 514 项通过，含 326 项 Python、168 项 Web、13 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志复查了实际提交、四项新增终端回归及跨端交接用例。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48133489464/job/147715651938)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同次尝试及同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48133489361/job/147715654388)

## 当前风险与下一阶段

配置保存的原件和摘要仍需从可信渠道交接。下一批可检查已有 JiuwenSwarm 接入和登记 Agent 的合成操作，从实际卡点选择一条能复用调查与独立核验的路径。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
