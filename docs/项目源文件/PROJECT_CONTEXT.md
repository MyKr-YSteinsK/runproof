# RunProof 项目上下文

RunProof 为会真实改变业务状态的 Agent 提供调查、验证和可复跑的回归。它要回答的是「指令发出去以后，业务到底有没有变，现有证据够不够继续」。项目所有者在 2026-12-08 把竞赛竞争力放在首位。实际用途是事故后维护者可以独立确认并交接写入结果。 [长期目标](../project/PROJECT_BRIEF.md) · [D-032](../project/DECISIONS.md#d-032竞赛优先与阶段收口)

## 当前演示和工程能力

- 没回执的退款可查看三种结果。A 查到唯一收据，继续受限配置写入；B 验证已回滚，结束；C 当时查不到，停写转人工，后来的事实按其实际出现时间记录。可在线下用 CPython/SQLite 生成一份完整的模拟演练。 [演示](../../demo/rpf-133/index.html) · [复跑](RUNBOOK.md#三分钟离线演练)
- 本地 Reference 网页用受控合成业务，能按会话查到两域写入，分别保存执行时的 Witness 与之后的调查报告。独立验证器可分析有证据的效果和仍未确认的结论。 [本地操作](RUNBOOK.md#本地-reference-agent)
- Golden Demo 给工程读者展示故障、回归、统计和发行判定的来龙去脉。产品 CI、Canonical Gate 与已授权的发布是独立的状态。 [工程演示](../DEMO.zh-CN.md) · [实际验收结果](../project/CURRENT_STATE.md#验收与交付)

评委可从单页入口看到事实与原证据。公开历史回放的模型请求与当前本地零 Provider 演练各自标明。当前支持范围、局限和下一轮清单集中在 [阶段报告](../project/STAGE_CLOSEOUT.md)。初赛冻结工程、PPT 和历史使用记录见 [归档](../history/MAINTENANCE_ARCHIVE.md)，实际投递或晋级依据单独的回执。

## 下一阶段与协作

现有 ConfigCenter 配置写入支持请求回执和版本前提，已有合成 CI 实证。RunProof 有编排裁决和只读证据验证，具备先做一个配置保存接缝的条件。接入路径、胜出条件、失败时的停手边界和第三方框架取舍见 [升级评审](UPGRADE_REVIEW.md)。

日常工作在唯一 Codex Local 主线，涉及产品、架构、研究、验收或授权的变化在同一对话由项目所有者确认。仓库链接、当前 SHA、保留文件和可用证据从 [接手索引](HANDOFF_INDEX.md) 核实。维护操作以根 [AGENTS.md](../../AGENTS.md) 为准。
