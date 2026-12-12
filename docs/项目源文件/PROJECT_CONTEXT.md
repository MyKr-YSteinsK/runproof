# RunProof 项目上下文

RunProof 为会真实改变业务状态的 Agent 提供调查、验证和可复跑的回归。它要回答的是「指令发出去以后，业务到底有没有变，现有证据够不够继续」。本阶段目标是争取 openJiuwen 智能体创新大赛获奖。实际用途是事故后维护者可以独立确认并交接写入结果。 [长期目标](../project/PROJECT_BRIEF.md) · [D-032](../project/DECISIONS.md#d-032竞赛优先与阶段收口)

## 当前操作和工程能力

- [试判六次超时](RUNBOOK.md#先做六题再核对建议)向人或外部工具提供匿名题面，逐条核对收到的答卷。可从原材料重算复核页，并取回答卷的原始字节。
- [五路回复](RUNBOOK.md#核对五路回复)用同一份原件核对本机直读、openJiuwen、Pydantic AI、LangGraph 和 MCP 报告。可以先在浏览器试漏报与越权副本，再从终端重算。回复只含选中的请求明细和整组计数。
- [连续调查](RUNBOOK.md#三批交班练习与独立核验)核对 2～8 次交班，定位前后矛盾、旧件复用、接手后再次缺件的请求。接手人可从完整文件独立复算，或仅分享一笔调查。
- [单笔事故调查](RUNBOOK.md#按原请求调查补件和接手)按工具和完整请求号对齐前后读回。原件冲突、前批遗漏和缺读回继续保留待办。核对一份回执后可筛出已接手但仍需复核的请求。

- 交接目录搬家后，用原索引指纹与配置指纹核对桌面登记。工作台有独立的检查、重新登记和重连操作。重连结果与业务核验分别显示，待人工请求保持停写。[WorkSwarm 操作](RUNBOOK.md#搬迁后核对-workswarm-连接)

- 没回执的退款可查看三种结果。A 查到唯一收据，继续受限配置写入；B 验证已回滚，结束；C 当时查不到，停写转人工，后来的事实按其实际出现时间记录。可在线下用 CPython/SQLite 生成一份完整的模拟演练。 [演示](../../demo/rpf-133/index.html) · [复跑](RUNBOOK.md#三分钟离线演练)
- 本地 Reference 网页用受控合成业务，能按会话查到两域写入，分别保存执行时的 Witness 与之后的调查报告。独立验证器可分析有证据的效果和仍未确认的结论。 [本地操作](RUNBOOK.md#本地-reference-agent)
- ConfigCenter 的合成保存可以按原请求复核回执与历史。交接说明可下载；接手人用可信指纹在网页直接载入，也可在终端复核，同一次核对分别保留原交接和补件的结论。 [配置保存交接](RUNBOOK.md#核对一次-configcenter-保存)
- 只读接入可以直接保存注册文件。普通 Python、JiuwenSwarm 和固定回复的 Pydantic AI 均可对照 Reference Agent 与 ConfigCenter 的保存证据。以可信指纹核对注册文件，缺读回时转人工。 [只读接入](HANDOFF_INDEX.md#收到保存文件时)
- Golden Demo 给工程读者展示故障、回归、统计和发行判定的来龙去脉。产品 CI、Canonical Gate 与已授权的发布是独立的状态。 [工程演示](../DEMO.zh-CN.md) · [实际验收结果](../project/CURRENT_STATE.md#验收与交付)

当前支持范围、实际验收与下一轮清单见 [当前状态](../project/CURRENT_STATE.md)。公开回放、本地演练和先前阶段的实测各有记录。初赛冻结工程、PPT 和历史使用记录见 [归档](../history/MAINTENANCE_ARCHIVE.md)，实际投递或晋级依据单独的回执。 [阶段报告](../project/STAGE_CLOSEOUT.md)

## 下一阶段与协作

从[六题与复核页](HANDOFF_INDEX.md#六题答卷与复核页)接手。下一步检验修改 Agent 后哪些决定得到改善，哪些请求出现新错，尤其关注不该重试的场景。 [升级路线](../project/UPGRADE_ROADMAP.md) · [竞赛取舍](UPGRADE_REVIEW.md#参赛执行计划)

日常工作在唯一 Codex Local 主线，涉及产品、架构、研究、验收或授权的变化在同一对话由项目所有者确认。仓库链接、当前 SHA、保留文件和可用证据从 [接手索引](HANDOFF_INDEX.md) 核实。维护操作以根 [AGENTS.md](../../AGENTS.md) 为准。
