# RunProof 作品与展示材料

## 竞赛主张

**一次工具超时，三个不同的业务结果。** Agent 提出下一步，独立读回查清订单与配置发生了什么。Controller 依据当时的证据决定继续还是停手。另一位维护者可以在停服务后复核。现场先走三分钟演示，问到工程底座时再展示状态、独立 verifier、回归与发行证据。

| 材料 | 用途 |
| --- | --- |
| [五路回复和完整材料](RUNBOOK.md#核对五路回复) | 五份工具回复都报两笔，补回第一批后有四笔。请接手人从原件查出两笔差异。 |
| [改版前后](RUNBOOK.md#一条命令重现风险转移) | 两轮同样有三笔重试风险。沿第 7 笔看发货如何出现新风险。 |
| [两组配置保存](RUNBOOK.md#第一次复核配置保存) | 末次快照相同，最早的读回相反。对照重复副本和独立证据。 |
| [六题与独立复核](RUNBOOK.md#先做六题再核对建议) | 用相同的当时事实对照两份建议，核对误判并复原原始文件。 |
| [三分钟脚本](../project/STAGE_CLOSEOUT.md#三分钟讲解)与[可直接打开的离线页](../../demo/rpf-133/index.html) | 现场故障效果、证据与处置。 |
| [本地复跑和交接](RUNBOOK.md#三分钟离线演练) | 评委或面试官自己取得原事件、SQLite、收据，并换目录复核。 |
| [当前能力与验收](../project/CURRENT_STATE.md) | 说明两域作用、可信边界及精确的 CI 来源。 |
| [ConfigCenter 联动评审](UPGRADE_REVIEW.md) | 解释怎样从合成退款过渡到真实运维接口，哪些证据已经到手。 |

## 作品组合与面试

RunProof 可以承担 AI 工程可靠性的主讲项目。ConfigCenter 体现配置系统、版本一致性与恢复；RED:REPEAT 或 bangumi-side-b 可辅助展示面向用户的产品交付。两仓已有可各自验证的结果。现场串联需按同一演练记录并接受交叉核验。 [ConfigCenter](https://github.com/MyKr-YSteinsK/config-center) · [旧作品资料](https://github.com/MyKr-YSteinsK/runproof/blob/888456c4bebf7145bdbcdce24b20f7f56ffdd129/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/PORTFOLIO.md)

用四个证据点说明个人工作。现场能还原一笔状态变化，能证明故障后为何停手，能把确认过的行为做成回归，能从他人提供的文件独立复核。优先举可运行的例子，性能、竞赛成绩、线上使用和第三方兼容性按实测与回执陈述。

从 12 月 10 日阶段包可取 RPF-254 的同场视频、PPT、技术说明与对应接收原件。初赛历史材料仍按原源码、包与报告身份定位。后续按实际赛题和候选源码更新这套材料。 [当前资料索引](HANDOFF_INDEX.md#阶段资料与压缩包) · [历史归档](../history/MAINTENANCE_ARCHIVE.md) · [参赛计划](UPGRADE_REVIEW.md#参赛执行计划)
