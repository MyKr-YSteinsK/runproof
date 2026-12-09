# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-266 让 JiuwenSwarm 一次核对 ConfigCenter 的原交接和补充快照，保留各自支持的结论和版本。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #155](https://github.com/MyKr-YSteinsK/runproof/issues/155)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。网页和终端可读写同一份交接说明，以原请求号和固定文件摘要复核原件，加入补充快照后分别展示实际结论。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 从第三方工具核对保存的证据 | JiuwenSwarm 的只读 MCP 可核对 Reference Agent 的调查与原 Witness，或对照 ConfigCenter 的原交接和补件。准备命令核对材料的请求身份和摘要，保存原字节并生成独立的注册项。 [Reference Agent](../项目源文件/RUNBOOK.md#用-jiuwenswarm-按请求号核对保存的证据) · [ConfigCenter](../项目源文件/RUNBOOK.md#用-jiuwenswarm-核对-configcenter-保存交接) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-266 实现提交为 `c6c2bf8e096f4c407e45e5b2ad0d4dabb1a533d2`。ConfigCenter 准备入口沿用终端比较逻辑。原交接与补件各用可信摘要固定，同一调用能分别取得两份核验结论。补件后来丢失时保留原交接实查结果，并标明本次对照需要人工。实际命令、退出码和主线对账见 `.local/rpf-266/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/c6c2bf8e096f4c407e45e5b2ad0d4dabb1a533d2)

- **本机验收。** 56 项聚焦测试和 Edge 交接回归通过。关闭网页后，真实 JiuwenSwarm 与独立终端对照 4 组。一次合成保存的原结果为版本 2，两份快照分别读到版本 3 和 4。错请求、错库、错摘要和缺摘要在准备时退回。换回 Reference Agent 原件也通过，Provider 0。
- **产品 CI。** 实现提交的 546 项通过，含 358 项 Python、168 项 Web、13 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志核对了实际提交、5 项新增回归和两份浏览器交接的配对。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48282138357/job/148227213454)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。已核对同一次运行、同次尝试和同一提交的日志与制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48282138295/job/148227215250)

Reference Agent 的调查与原 Witness 一步准备见 `.local/rpf-265/delivery.json`。ConfigCenter 的合成保存和原交接准备见 `.local/rpf-263/delivery.json` 和 `.local/rpf-264/delivery.json`。 [终端操作](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

## 当前风险与下一阶段

原件和摘要需从可信渠道交接。下一批可用第二个 Agent 框架复核同一组合成证据，检查确认、转人工和错请求拒绝是否一致。本机留存的 Pydantic AI 2.57.0 已核对入口源码并导入离线测试模型，可用固定回复和现有只读工具试跑。预查见 `.local/rpf-266/next-sdk.json`。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
