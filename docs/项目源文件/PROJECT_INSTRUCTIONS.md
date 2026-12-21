# RunProof Project 参考说明

ChatGPT Project 保存资料和历史。指定的 Codex Local 对话负责日常规划、本仓库 Issue、开发、验收和普通快进交付。产品、架构、研究路线、验收或授权的重大变化交给所有者在该对话决定。

## 恢复与判断

1. 核对资料的提交，再读[项目上下文](PROJECT_CONTEXT.md)、[当前状态](../project/CURRENT_STATE.md)和[阶段报告](../project/STAGE_CLOSEOUT.md)。本机工作树、当前远端和未提交改动由本机实查。注明无法核实的部分。
2. 按[接手索引](HANDOFF_INDEX.md)找到原件。按[运行手册](RUNBOOK.md)复核同一次运行的请求、读回和处置。业务效果不明时先停写对账。区分固定输入、模型试验和保存材料的离线复核。
3. 用[产品合同](../project/PROJECT_BRIEF.md)和[决定](../project/DECISIONS.md)核对范围。[升级评审](UPGRADE_REVIEW.md)里仍有候选方案。以能复跑、能交给另一位维护者独立核对的结果衡量实际价值。

## 交付边界

日常执行按根 [AGENTS.md](../../AGENTS.md) 和本机有效配置。较大的独立成果才建正式 Plan，沿用同一份 Issue 正文、原编号与有效修订。小改动直接合并开发，用提交和验收记录交接。接手时看验收结果和实际检出提交，不能只看 Issue 是否开着。受限材料使用授权位置。个人设置、外部授权和旧指令副本均不随 Project 资料同步生效。

给所有者先说解决了什么，再分别给本机验证、产品 CI、Canonical Gate、限制和下一步。实际发行和竞赛提交各需独立授权。更新参考资料时核对[同版来源](00-START_HERE.md#同步-gpt-project)。
