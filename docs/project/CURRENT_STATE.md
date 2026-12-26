# RunProof 当前状态

[RPF-609 rev-1 计划与交付](https://github.com/MyKr-YSteinsK/runproof/issues/498) · [从源码复现](COMPETITION_REHEARSAL.md#从源码复现) · [阶段报告](STAGE_CLOSEOUT.md)

索取单可按条复制给对应保管人。账务人员可核对回执对应的工单，交班人可用登记指纹找回原件。收到修订后用同一索取单分次复算。[分人补件](SHIFT_HANDOFF.md#分别向保管人索取材料)。

接班人核对两包后，可以逐笔查看仍待查的请求。点开疑点即可看到两边的原始字段和工单，终端复算也逐笔列出理由。[追查一笔待办](SHIFT_HANDOFF.md#从复核结果追到一笔待办)。

分次到件时按可信指纹从同名文件中找回旧记录和补件包，缺件时显示要找的用途和指纹。找齐后重算，再加入本次新件。[接续操作](SHIFT_HANDOFF.md#从上一班的补件包继续收件)。

一笔退款可单独索回匹配回执。新版登记范围变小后，上一班的冲突仍留在待查清单。[按笔索取证据](SHIFT_HANDOFF.md#按笔索取证据与核对补件) · [对照两次跨包对账](SHIFT_HANDOFF.md#对照两次跨包对账)

**同一次配置保存，两个交接包单独核对都没有待查项。合起来一看，一份说已提交，一份说已回滚。** 从[多笔交接](SHIFT_HANDOFF.md#查漏单和跨包冲突)打开分包样例，选择「两包都收到」。也可以[找出两笔 1 分钱差额](SHIFT_HANDOFF.md#找出两笔一分钱差额)，再看哪些业务没有警示却仍需核对。

## 当前能做什么

| 维护者的问题 | 从这里开始 |
| --- | --- |
| 同额换单和分包冲突怎么查 | [从上游原件核对范围](SHIFT_HANDOFF.md#从原件核对两包) · [复算补查文件](SHIFT_HANDOFF.md#用命令行核对补查)。 |
| 交接的是同一笔吗，补件改变了什么 | [核对工单、原件和清单](SHIFT_HANDOFF.md#自己收发工单) · [独立填表](SHIFT_HANDOFF.md#独立填表) · [普通 Python 复算](SHIFT_HANDOFF.md#用普通-python-重算)。 |
| 先看三个不同结果 | [普通 Python 三分钟练习](../项目源文件/RUNBOOK.md#三分钟离线演练) · [安装核验与 openJiuwen 六格](../项目源文件/RUNBOOK.md#准备-openjiuwen)。固定提议可重复运行。 |
| 模型查了什么，还缺什么 | [查看同额错单和回滚冲突](INVESTIGATION.md#先看一笔) · [复算 88 次调查](INVESTIGATION.md#如何判断-agent-的价值)。只在另行授权的合成试验中调用模型。 |
| 退款会不会重发，配置是否仍为原版本 | [隔离计数对照](INVESTIGATION.md#补件与重发) · [按原件查退款或保存](INVESTIGATION.md#对接已有证据)。 |
| 交接材料是漏列还是丢了 | [回到有争议的原件](../项目源文件/RUNBOOK.md#核对漏列与缺件) · [独立联检](../../community/openjiuwen/README.md#独立核对两张表)。 |
| 需要保全原会话 | [本地参考 Agent](../项目源文件/RUNBOOK.md#本地-reference-agent) · [按文件类型复核](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。原 Witness 与后来取得的读回分别保留。 |
| 评估 Agent 改版 | [按原题复测](../项目源文件/RUNBOOK.md#检查改版风险) · [检查跨业务风险转移](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。 |

## 社区工具

[七项独立资产](../../community/openjiuwen/README.md)共八个 ZIP，连接器有两版。退款、交接两插件各三个工具已在本地逐个调用和联合复核。送审状态、上游修复与协议阻塞见[贡献记录](../../community/openjiuwen/ECOSYSTEM.md)。本轮没有变更发布状态。

## 验收与交付

旧批次材料与两次对账结果均可在终端独立核验。补件的正反测试包含错交同额工单、两件正确补齐、收到仍有冲突的回执，以及用更小清单移去冲突后保留旧待办。[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)。

[干净收件验证](STAGE_CLOSEOUT.md#两包收齐后逐笔核对待办)覆盖总数相同但名单换了一笔、原始字段定位和下载后复算。恢复流程的交付基线见 [#498](https://github.com/MyKr-YSteinsK/runproof/issues/498) 和[历史索引](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

索取单覆盖已有工单中可定位的回执、状态和登记原件缺口。旧记录能够复算已知范围的交接；签发人身份、真人首用和跨机验证仍缺独立证据，RPF-74 的历史反例保留。[后续验证方向](UPGRADE_ROADMAP.md#接下来优先解决什么)。
