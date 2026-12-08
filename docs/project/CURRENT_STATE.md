# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-258 用真实 openJiuwen SDK 提议单笔配置保存，并在合成 MySQL 上验证单次发送、丢回复后拒绝重发和独立核验。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #147](https://github.com/MyKr-YSteinsK/runproof/issues/147)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。调查命令按原请求号核对原意图及快照的摘要，区分原保存版本与采集时的当前版本。旧备份和读回失败保留待人工。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-258 实现提交为 `568204ee6bebddb79ef2a3c1fd11ab4705fb10b3`。实测使用 openJiuwen 0.1.21、MySQL 8.0.46 和 ConfigCenter `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 的服务包。原提议、拒发记录、只读回执和最终主线对账见 `.local/rpf-258/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/568204ee6bebddb79ef2a3c1fd11ab4705fb10b3) · [ConfigCenter 对应制品](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687)

- **本机验收。** 31 项检查、旧归档核验和五组既有 H2/MySQL 证据复核通过，Provider 调用 0。SDK 记录三个保存提议和两个重试提议。服务各只收到一次原请求，两个重试均在发送前被拦住。正常和丢回复组独立确认 v2，缺回执权限组保持待人工。三个进程已关闭，接收副本用无 SDK 的解释器复核。
- **产品 CI。** 实现提交的 501 项通过，含 320 项 Python、164 项 Web、11 项浏览器回归、5 项 Node 和 1 项旧归档验证。从日志复查了同一提交和新增七项测试。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48074923074/job/147507252197)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同次尝试及同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48074923115/job/147507252953)

## 当前风险与下一阶段

已在专用合成库验证 Agent 提议、单次发送、拒绝重发及关停后独立核验。下一批可将保全的配置保存文件接入现有调查页，从原请求号展示原版本、当前版本和待人工原因，再验证错文件与缺快照的交接。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
