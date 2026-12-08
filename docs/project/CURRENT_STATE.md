# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-260 让操作者复制 ConfigCenter 保存核验的交接说明。接手人可粘贴说明、重验原件，再对照得到补充快照前后的结论。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #149](https://github.com/MyKr-YSteinsK/runproof/issues/149)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。本机调查页可复制或粘贴原请求号及摘要，用原意图重新核验交接材料和补充快照，并排查看独立结论。现有命令仍可单独核验原件。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-260 实现提交为 `10b18aeb4a6b84351f4f1716ac0da388e80f286d`。交接文本保存原请求号、文件摘要及核验结果。接收方按原始字节和已有规则重算，两次核验共享同一份固定意图。实跑结果及主线对账见 `.local/rpf-260/delivery.json`。既有浏览器证据、openJiuwen 单次发送和拒发记录分别见 `.local/rpf-259/delivery.json` 和 `.local/rpf-258/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/10b18aeb4a6b84351f4f1716ac0da388e80f286d)

- **本机验收。** 168 项 Web、13 项 Edge 回归通过。四组保全 H2/MySQL 资料完成复制、接收和补件对照，停服务后终端结果一致，原文件字节及修改时间一致。覆盖错摘要、错请求、错库、改结论、剪贴板拒绝及迟到回复。Provider 与外部浏览器请求均为 0。
- **产品 CI。** 实现提交的 510 项通过，含 322 项 Python、168 项 Web、13 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志复查了实际提交和五项新增回归。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48126607383/job/147691191697)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同次尝试及同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48126607041/job/147691191708)

## 当前风险与下一阶段

配置保存的原件和摘要仍需从可信渠道交接。下一批可核查终端能否直接读取网页复制的说明，让接手人关闭网页后继续复核和补件。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
