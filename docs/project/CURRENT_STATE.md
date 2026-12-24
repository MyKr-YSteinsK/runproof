# RunProof 当前状态

2026-12-24 · [RPF-605 rev-1 计划与实际交付](https://github.com/MyKr-YSteinsK/runproof/issues/494) · [从源码复现](COMPETITION_REHEARSAL.md#从源码复现) · [阶段报告](STAGE_CLOSEOUT.md)

**两笔退款都是 35 元，补齐材料后，一笔能确认记账，另一笔反而需要停下核对。** 从[多笔交接](SHIFT_HANDOFF.md)开始，点「补齐样例 7、8」，比较 Q3 和 Q4。可取回每份原件，或把核对表交给另一人，按证据所在位置核对答卷。

## 当前能做什么

| 维护者的问题 | 从这里开始 |
| --- | --- |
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

[受检功能版 4ef4386](https://github.com/MyKr-YSteinsK/runproof/commit/4ef43867e362c7bd368734a98af5a97f2c76c853)在新源码目录用普通 Python 核对 25 条命令。83 项调查与交接、360 项兼容、476 项网页、11 项服务、17 项社区及两条浏览器路径通过。openJiuwen 实际调用 10 次只读工具，结果与普通 Python 一致。无新模型调用。详见[证据索引](../项目源文件/HANDOFF_INDEX.md#多笔交接与答卷)。

同一提交的[产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51562486439/job/159360887601)通过 1,491 项。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51562486488/job/159360888207)必需 987 项，982 通过、5 按规则跳过、缺 0。运行与制品的提交、尝试编号一致。文档回写后的主线结果见 [#494 回执](https://github.com/MyKr-YSteinsK/runproof/issues/494)。[上轮主线基线](../history/MAINTENANCE_ARCHIVE.md)保留在原提交。

## 当前风险与下一阶段

回滚检查有意只看必要字段。合成组合中 240 次警示有 96 次还漏掉其他疑点，已由完整核验标明。[下一步先量化哪些补查有用](UPGRADE_ROADMAP.md#接下来优先解决什么)。原按需规则仍是单笔默认路径。RPF-74 的历史反例仍保留。未验证真人首用、实体手机、跨机交接、签发人身份和登记前是否漏报。没有授权重试、提交比赛或发行。
