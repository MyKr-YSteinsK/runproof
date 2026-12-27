# RunProof 当前状态

[从源码复现](COMPETITION_REHEARSAL.md#从源码复现) · [阶段报告](STAGE_CLOSEOUT.md) · [RPF-620 交付检查](https://github.com/MyKr-YSteinsK/runproof/issues/509) · [下一阶段](UPGRADE_ROADMAP.md#接下来优先解决什么)

**三份财务记录一致，回执仍可能属于另一笔退款。** [用同一笔做三组对照](REFUND_TRACE.md)。第 2 笔当时无法读回，控制器拦下配置写入，退款重试为 0。收班后，原会话能指出财务表和流水中的 5 行都用了第 1 笔的回执。另一个例子中回执正确，审批少了 1 分。

[52 组交接](STAGE_CLOSEOUT.md#三份材料共同用错回执)分别比较单看财务、只拿导出表查会话和整份交接核验。前两种检查各有盲点。完整核对保留了所有预设的待查原因。另用两场已保存的合成会话做对照，openJiuwen 共调用插件工具 36 次。换目录后用普通 Python 重建的 310 个文件与原件一致。没有新退款或模型请求。

## 当前能做什么

| 维护者的问题 | 从这里开始 |
| --- | --- |
| 只收到“昨天那笔 25 元” | [先补问发起人](REFUND_QUESTION.md) · [找回原工单](REFUND_ORIGIN.md#不记得第几笔时怎么接手) · [逐笔查整批](REFUND_BATCH.md)。 |
| 两位接班人分别拿到了一部分 | [分次收件](../../community/openjiuwen/REFUND_PROGRESS.md) · [合并进度](../../community/openjiuwen/REFUND_COMBINED.md) · [查原退款](REFUND_TRACE.md#接收整份合并记录)。 |
| 旧表少一笔，财务是晚收到还是漏了 | [只改通知截止位置](../../community/openjiuwen/REFUND_CUTOFF.md) · [从流水找原行](STAGE_CLOSEOUT.md#旧表少一笔该查谁)。 |
| 两张回执为何收到三次通知，哪一笔变过 | [核对两版原件](../项目源文件/HANDOFF_INDEX.md#两版退款账本) · [改限额或补旧表](../../community/openjiuwen/REFUND_REVIEW.md#先运行再改变一个条件)。 |
| 同样剩 20 件，先前有没有占用过 | [复跑库存超时补查](../项目源文件/RUNBOOK.md#复跑库存超时后的只读补查)。 |
| 同额换单和分包冲突怎么查 | [从上游原件核对范围](SHIFT_HANDOFF.md#从原件核对两包) · [复算补查文件](SHIFT_HANDOFF.md#用命令行核对补查)。 |
| 交接的是同一笔吗，补件改变了什么 | [核对工单、原件和清单](SHIFT_HANDOFF.md#自己收发工单) · [独立填表](SHIFT_HANDOFF.md#独立填表) · [普通 Python 复算](SHIFT_HANDOFF.md#用普通-python-重算)。 |
| 先看三个不同结果 | [普通 Python 三分钟练习](../项目源文件/RUNBOOK.md#三分钟离线演练) · [安装核验与 openJiuwen 六格](../项目源文件/RUNBOOK.md#准备-openjiuwen)。固定提议可重复运行。 |
| 模型查了什么，还缺什么 | [查看同额错单和回滚冲突](INVESTIGATION.md#先看一笔) · [复算 88 次调查](INVESTIGATION.md#如何判断-agent-的价值)。只在另行授权的合成试验中调用模型。 |
| 退款会不会重发，配置是否仍为原版本 | [隔离计数对照](INVESTIGATION.md#补件与重发) · [按原件查退款或保存](INVESTIGATION.md#对接已有证据)。 |
| 交接材料是漏列还是丢了 | [回到有争议的原件](../项目源文件/RUNBOOK.md#核对漏列与缺件) · [独立联检](../../community/openjiuwen/README.md#独立核对两张表)。 |
| 需要保全原会话 | [本地参考 Agent](../项目源文件/RUNBOOK.md#本地-reference-agent) · [按文件类型复核](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。原 Witness 与后来取得的读回分别保留。 |
| 评估 Agent 改版 | [按原题复测](../项目源文件/RUNBOOK.md#检查改版风险) · [检查跨业务风险转移](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。 |

## 社区工具

[七项独立资产](../../community/openjiuwen/README.md)共八个 ZIP，连接器有两版。公开目录核到五项，另两件插件可从仓库单独取用。两份上游修复仍待贡献协议检查。[公开版本与修复记录](../../community/openjiuwen/ECOSYSTEM.md)

## 验收与交付

[六格固定回复](STAGE_CLOSEOUT.md#从干净源码核对六格退款)每场拦下两次错误配置提议，退款重试为 0。[真实模型的历史提议](INVESTIGATION.md#如何判断-agent-的价值)与离线策略分开统计。[配置保存](SHIFT_HANDOFF.md#查漏单和跨包冲突)与[库存补查](STOCK_SITE_ACCEPTANCE.md)分别有离线对照。详细复查入口见[交接索引](../项目源文件/HANDOFF_INDEX.md)。

[两版退款账本与独立插件](STAGE_CLOSEOUT.md#两版退款账本与独立插件)在同一进程连续自动轮换超过 30 分钟。31 轮共执行 114 次 SDK 工具调用，另一目录重算 31 轮均相符，模型请求 0。旧批次跨包对账、同额错件和冲突补件见[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)。

[干净收件验证](STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)覆盖总数相同但名单换了一笔、原始字段定位和下载后复算。恢复流程的交付基线见 [#498](https://github.com/MyKr-YSteinsK/runproof/issues/498) 和[历史索引](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

接下来优先检查发起人第一次答非所问时，系统能否明确指出哪一项需要补证。只有旧记录和旧指纹，无法判断是否另有新材料。真实签发人、财务流水完整性、语言模型在补问中的增益与真人首用仍需证据。RPF-74 的历史反例保留。[验证办法与边界](UPGRADE_ROADMAP.md#接下来优先解决什么)
