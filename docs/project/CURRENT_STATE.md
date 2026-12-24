# RunProof 当前状态

2026-12-24 · [RPF-604 rev-1 计划与实际交付](https://github.com/MyKr-YSteinsK/runproof/issues/493) · [从源码复现](COMPETITION_REHEARSAL.md#从源码复现) · [阶段报告](STAGE_CLOSEOUT.md)

**一张同额回执可能属于另一笔退款。** 从[超时调查单](INVESTIGATION.md)的第 11 笔看原始错误提议，再看同题第 33 笔。两次都停下，前一次由核验器拦截，后一次模型主动交给人工。接班人能得到当时证据、待办、补件前后的判断和可离线复算的原始工单。

## 当前能做什么

| 维护者的问题 | 从这里开始 |
| --- | --- |
| 先看三个不同结果 | [普通 Python 三分钟练习](../项目源文件/RUNBOOK.md#三分钟离线演练) · [安装核验与 openJiuwen 六格](../项目源文件/RUNBOOK.md#准备-openjiuwen)。固定提议可重复运行。 |
| 模型查了什么，还缺什么 | [查看同额错单和回滚冲突](INVESTIGATION.md#先看一笔) · [复算 88 次调查](INVESTIGATION.md#如何判断-agent-的价值)。只在另行授权的合成试验中调用模型。 |
| 退款会不会重发，配置是否仍为原版本 | [隔离计数对照](INVESTIGATION.md#补件与重发) · [按原件查退款或保存](INVESTIGATION.md#对接已有证据)。 |
| 交接材料是漏列还是丢了 | [回到有争议的原件](../项目源文件/RUNBOOK.md#核对漏列与缺件) · [独立联检](../../community/openjiuwen/README.md#独立核对两张表)。 |
| 需要保全原会话 | [本地参考 Agent](../项目源文件/RUNBOOK.md#本地-reference-agent) · [按文件类型复核](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)。原 Witness 与后来取得的读回分别保留。 |
| 评估 Agent 改版 | [按原题复测](../项目源文件/RUNBOOK.md#检查改版风险) · [检查跨业务风险转移](../项目源文件/RUNBOOK.md#一条命令重现风险转移)。 |

## 社区工具

[七项独立资产](../../community/openjiuwen/README.md)共八个 ZIP，连接器有两版。退款、交接两插件各三个工具已在本地逐个调用和联合复核。送审状态、上游修复与协议阻塞见[贡献记录](../../community/openjiuwen/ECOSYSTEM.md)。本轮没有变更发布状态。

## 验收与交付

本地用干净的源码子集复核了首次准备、调查单与补件，45 项专项 Python、351 项兼容测试、467 项 Web、11 项服务测试、17 项社区测试和两个关键浏览器流程通过。三组浏览器上下文轮换 31 次，首末相隔 1801.961 秒。详见[证据索引](../项目源文件/HANDOFF_INDEX.md#主动调查与交接)。

[实现版 0fdc867](https://github.com/MyKr-YSteinsK/runproof/commit/0fdc867be8defc453df92c8df16086f6cb9aefac) 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51531307636/job/159258065818)通过 1,436 项，含 903 项 Python、467 项 Web、37 项浏览器、11 项服务、17 项社区及 1 项旧包兼容测试。[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/51531307764/job/159258066177) 必需 987 项，982 通过、5 按规则跳过，缺 0 项。检出与三份制品均为该次运行首轮，未更改准入规则。交付记录提交的最终检出与检查结果见 [#493 回执](https://github.com/MyKr-YSteinsK/runproof/issues/493)。[上一版基线](../history/MAINTENANCE_ARCHIVE.md)单独保留。

## 当前风险与下一阶段

按需规则在首轮合成材料中为 44/44，优先作为离线处置路径。模型能选工具，在同题组仍可能把相互矛盾的记录判成回滚。下一步[检查冲突材料能否被完整交接](UPGRADE_ROADMAP.md#接下来优先解决什么)。RPF-74 的历史反例仍保留。工单复算不证明签发者、生产效果或重试授权。真人首次使用、实体手机、跨设备交班、竞赛提交和发行不在本次验收内。
