# RunProof 当前状态

2026-12-24 · [RPF-606 rev-1 计划与交付](https://github.com/MyKr-YSteinsK/runproof/issues/495) · [从源码复现](COMPETITION_REHEARSAL.md#从源码复现) · [阶段报告](STAGE_CLOSEOUT.md)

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

[受检代码 547afb7](https://github.com/MyKr-YSteinsK/runproof/commit/547afb78cc017b153da6b3a0f3b6dd061e18e246)在干净的源码目录完成 33 次命令检查，含 13 次拒绝错误输入。9 份网页下载件与原记录一致。另查 109 项调查与交接、351 项兼容、483 项网页、11 项服务、17 项社区和两条浏览器路径。一次 Edge 退出超时，隔离和联跑复查均通过。openJiuwen 与普通 Python 的 12 次对照结果一致，无新模型请求。[证据索引](../项目源文件/HANDOFF_INDEX.md#跨包对账与补查)

[补查修正版 d2fa144](https://github.com/MyKr-YSteinsK/runproof/commit/d2fa144edaac4fb4212ba36dc4aa21b9e7163131)的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51575901225/job/159405699006)通过 1,524 项。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51575901207/job/159405699396)的 987 项必需检查中，982 通过、5 按规则跳过、缺项 0。之后增加了对争议字段的直接定位和焦点检查，最终检出、两类检查与制品见 [#495 交付记录](https://github.com/MyKr-YSteinsK/runproof/issues/495)。[上轮基线](../history/MAINTENANCE_ARCHIVE.md)。

## 当前风险与下一阶段

回滚补查只能解释已发出的警示。十笔练习里 Q7、Q8 没有警示，仍须人工核对。[接下来优先做缺件交接与复查](UPGRADE_ROADMAP.md#接下来优先解决什么)。已知上游范围以外的遗漏、签发人身份、真人首用和跨机验证仍缺独立证据。RPF-74 的历史反例保留。未授权重试、参赛上传或发行。
