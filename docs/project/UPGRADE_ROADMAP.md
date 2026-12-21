# RunProof 下一阶段

以维护者能否在出错后作出正确决定来选题。先核对[当前能力](CURRENT_STATE.md#当前能做什么)和[已有验收](STAGE_CLOSEOUT.md)。日常任务在复现和查重后才分配编号，正式目标和验收沿用对应 Issue。

## 接下来优先解决什么

| 优先顺序 | 先做的对照 | 什么结果会改变做法 |
| --- | --- | --- |
| 1. 只有一张等额收据，怎么知道它是否对应这笔订单 | 固定原退款、金额、收据编号和张数，分别只改收据的订单编号、状态、提交修订号。三者在调查区显示相同，交接中可见状态和修订号。再核对订单编号缺失、读回失败和执行前就被拒绝的记录。 | 若接手人仍需翻原件才能区分订单归属错误和状态变化，按同一操作指出需要核对的字段，保留未知和停写语义。操作编号不匹配的输入仍交由原核验器拒绝。 |

[RPF-582](https://github.com/MyKr-YSteinsK/runproof/issues/471) 已能[按原件位置核对多条退款收据](../项目源文件/RUNBOOK.md#多条收据如何定位)，区分同号内容相同、同号冲突、编号仅出现一次和缺号。

[RPF-581](https://github.com/MyKr-YSteinsK/runproof/issues/470) 已能[对照执行时、订单与收据的金额及币种](../项目源文件/RUNBOOK.md#核对退款金额和币种)。收据单列，网页无法精确展示的金额需查离线原件。

[RPF-580](https://github.com/MyKr-YSteinsK/runproof/issues/469) 在网页和交接中[分开显示配置执行时与调查时的记录](../项目源文件/RUNBOOK.md#旧收据还在但配置版本不同)。保留旧收据不能证明当前配置仍是原版本。

[RPF-579](https://github.com/MyKr-YSteinsK/runproof/issues/468) 支持[从原凭证找到操作编号](../项目源文件/RUNBOOK.md#只有原凭证时找操作编号)。整份摘要保留收据数，按操作编号查具体收据。执行时的读回不能证明现状。

[RPF-578](https://github.com/MyKr-YSteinsK/runproof/issues/467) 在网页和独立文件核验中分开显示[配置提议和实际效果](../项目源文件/RUNBOOK.md#配置提议和实际效果)。两份报告的业务数据相同也能查出原会话进度的差异。

[RPF-577](https://github.com/MyKr-YSteinsK/runproof/issues/466) 的[独立核验摘要](../项目源文件/RUNBOOK.md#从核验摘要读懂退款反馈)可直接查看反馈是否到达下一次观察。两份报告分开取证，业务读回相同也能看出观察记录的差异。

[RPF-576](https://github.com/MyKr-YSteinsK/runproof/issues/465) 在网页调查与交接摘要中保留[原始退款反馈](../项目源文件/RUNBOOK.md#退款时的记录)。同一张事后收据下，8 份记录的网页与按操作编号核验结果相符。

[RPF-575](https://github.com/MyKr-YSteinsK/runproof/issues/464) 可[独立复核补件报告](../项目源文件/RUNBOOK.md#复核收到的退款通知报告)。正确、过期和漏报三份材料即使总数一致也能分开。原表来源仍须独立确认。

[RPF-574](https://github.com/MyKr-YSteinsK/runproof/issues/463) 可[对照同一批退款通知](../项目源文件/RUNBOOK.md#对照两次退款通知清单)。补入凭证后会重新检查所有事件，列出哪些疑点新增、持续或消失。改写原有凭证与删行会拒收。

[RPF-573](https://github.com/MyKr-YSteinsK/runproof/issues/462) 已用单张凭证、两张凭证、无读回和部分缺件分别核对社区工具与主系统。主系统用独立读回判断，证据冲突或不可用时拒绝再次退款。社区工具只检查已提供的清单，新版可按原始行定位凭证与内容疑点。

[RPF-572](https://github.com/MyKr-YSteinsK/runproof/issues/461) 在两组同时缺原意图时依次补 A、补 B。旧记录和错组清单均未被当成正确材料。对照报告与一次交齐相同。两次引用同一份快照时，选择两份副本也能取回相同的压缩包。

[RPF-571](https://github.com/MyKr-YSteinsK/runproof/issues/460) 已用同一笔保存的 7 组材料复核网页和终端。完整报告匹配后仍需人工。缺文件与同请求的旧记录均要求补件，只有反向报告逐字节匹配才提示确认顺序。

[RPF-570](https://github.com/MyKr-YSteinsK/runproof/issues/459) 已验证改错文件、改错章节和改名后留下旧链接三种情况。改动接手入口时跑[快速校验](../项目源文件/RUNBOOK.md#快速校验)。

[RPF-569](https://github.com/MyKr-YSteinsK/runproof/issues/458) 已用受控进程验证退出检查。若再遇到浏览器超时，先保留[原始日志与结果文件](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)，看清理前的进程退出时间和各管道状态。历史两次失败没有完整时间记录，原因仍待证实。

## 已有能力可以直接复用

| 之前提出的问题 | 现在从哪里复核 |
| --- | --- |
| 退款超时能否分清已生效、回滚和未知 | [三格独立复核](../项目源文件/RUNBOOK.md#三分钟离线演练)和[固定回复的六格](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)。 |
| 总分变好时是否新增危险重试 | [原题改版和复测](../项目源文件/RUNBOOK.md#检查改版风险)、[跨业务对照](../项目源文件/RUNBOOK.md#一条命令重现风险转移)和[专项复测](../项目源文件/RUNBOOK.md#复测退款分歧)。 |
| 能不能接手一份配置保存调查 | [两组练习](../项目源文件/RUNBOOK.md#第一次复核配置保存)、[核对旧清单](../项目源文件/RUNBOOK.md#核对之前发过的清单)和[独立核对收到的报告](../项目源文件/RUNBOOK.md#核对收到的差异报告)。 |
| 多个工具意见一致是否足够 | [从完整原件解释各份回复](../项目源文件/RUNBOOK.md#核对五路回复)。材料范围一致才有比较基础。 |
| 另一位使用者能否从已有文件复原 | [按文件选核验器](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。[旧路线和逐轮结果](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/UPGRADE_ROADMAP.md)可按原版本查。 |

## 需要单独决定的方向

先用现有 openJiuwen、JiuwenSwarm、Pydantic AI、LangGraph 和普通 Python 的保存材料检查同一问题。只有新宿主能检验现有路径没有覆盖的行为，或两个使用方确实都遇到相同接入困难时，才值得评估另一套适配。真实模型效果、正式接入 ConfigCenter 及其他外仓、业务写入、发行门禁调整和平台提交由所有者决定。[已确认边界](DECISIONS.md) · [竞赛取舍与候选](../项目源文件/UPGRADE_REVIEW.md)
