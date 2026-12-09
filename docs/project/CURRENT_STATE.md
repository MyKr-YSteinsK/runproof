# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-262 让 JiuwenSwarm 按原请求号核验操作者选定的调查和原 Witness，并报告保存的读回能否确认业务变化。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #151](https://github.com/MyKr-YSteinsK/runproof/issues/151)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。网页和终端可读写同一份交接说明，以原请求号和固定文件摘要复核原件，加入补充快照后分别展示实际结论。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 从第三方工具核对保存的调查 | JiuwenSwarm 可调用只读 MCP 工具，按原请求号查看选定证据的核验结果。操作者用可信交接的 SHA-256 固定两份文件。原 Witness 配对成功时，工具仍会单独判断保存的业务读回。 [接入步骤](../项目源文件/RUNBOOK.md#用-jiuwenswarm-按请求号核对保存的证据) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-262 实现提交为 `cbc64d5bcd731f132fa8b0e9eef03fe8afe71d57`。启动工具时选定一个请求、调查和原 Witness，调用时只提供该请求号。两份文件经匹配的源码核验并确认来自同一次执行，且两项保存的读回都有状态与收据时，工具报告 `SAVED_EFFECTS_CONFIRMED`。读回不足、缺原件或核验失败时，可按返回的缺口转人工。实际命令、退出码和主线对账见 `.local/rpf-262/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/cbc64d5bcd731f132fa8b0e9eef03fe8afe71d57)

- **本机验收。** 69 项 Python 回归与 7 项旧接入测试通过。固定版 JiuwenSwarm 管理器实跑 6 组文件，同一请求的终端独立核验逐组对照。即使原 Witness 通过配对，配置读回失败仍报 `NEEDS_REVIEW`。错请求、混会话、缺原件和摘要不符都得到明确结果。原件字节与时间一致，Provider 0。
- **产品 CI。** 实现提交的 523 项通过，含 335 项 Python、168 项 Web、13 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志复查了实际提交和 9 项新增回归。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48213817271/job/147996449796)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，已核对同一次运行、同次尝试和同一提交的日志与制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48213817318/job/147996450333)

ConfigCenter 网页与终端交接沿用 RPF-260 和 RPF-261 的证据，见 `.local/rpf-260/delivery.json` 与 `.local/rpf-261/delivery.json`。openJiuwen 单次发送和拒发见 `.local/rpf-258/delivery.json`。 [终端操作](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

## 当前风险与下一阶段

原件和摘要需从可信渠道交接。JiuwenSwarm 本轮实测覆盖固定版的工具管理器、合成 Reference Agent 会话和保存的文件。下一批可对照合成 ConfigCenter 保存的正常回复、回复丢失和缺读回三种情况，检查外部 Agent 能否凭原请求号接手现有回执与独立核验。先复用已有交接入口，再从实测中选择需要修正的一处。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
