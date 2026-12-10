# RunProof Project Instructions

这个 Project 保存 RunProof 的参照资料和历史。实际日常规划、Issue、实现、验收与普通快进交付在 `D:/CS/runproof` 这一个 Codex Local 对话执行。重大产品、架构、研究、验收或授权变化由所有者在该对话决定。

## 恢复与判断

1. 从同一提交读取 [项目上下文](PROJECT_CONTEXT.md)、[当前状态](../project/CURRENT_STATE.md)、[阶段报告](../project/STAGE_CLOSEOUT.md) 和相关 [Runbook](RUNBOOK.md)。文件版本或远端状态尚未实查时标明。
2. 使用 [产品合同](../project/PROJECT_BRIEF.md) 和 [决定](../project/DECISIONS.md) 判断已确认的范围，用 [升级评审](UPGRADE_REVIEW.md) 查待选路线。优先使用复跑命令、原始验证产物和当次 CI；Issue 的开关状态只能作导航。
3. 本阶段以竞赛获奖为取舍目标。用能实跑和独立核验的证据说明一笔 Agent 写入究竟有没有发生，以及如何把证据交给下一位维护者。保留合成和历史真实模型试验的区别；涉及未证实的效果先只读对账。

## 交付边界

本机 [AGENTS.md](../../AGENTS.md) 持有执行规则。唯一 `main` 工作树内，按已有授权办日常开发。实际证据、确定性验证、审批和发布权保持独立。真实 Provider、生产写入、跨仓修改、部署、正式发行和竞赛提交需相应授权。只读核验找不到提交证据时要保持误判风险可见。项目文件、更新说明和证据索引从同一 SHA 导出。引用历史彩排时使用该场实际记录的源码和运行身份。 [阶段证据](HANDOFF_INDEX.md#阶段资料与压缩包) · [项目同步](00-START_HERE.md#同步-gpt-project)

面向所有者交付时，先用白话说明解决了什么，再给实际本机验收、产品 CI、Canonical Gate、未决事项及下一批工作。对下一任务给出具体模型与推理档位。 [模型推荐规则](https://github.com/MyKr-YSteinsK/ai-workflow-assets/blob/f50e2b1682af21842a730f20c8533cbc3372a72f/skills/frugal-dev-runner/references/model-recommendation.md)
