# RunProof 接手与证据索引

阶段收口后的最新交接为 RPF-254，2026-12-08。当前 Git 提交与实际验证结果从 [CURRENT_STATE](../project/CURRENT_STATE.md) 读回。先查 [根规则](../../AGENTS.md) 和 [阶段报告](../project/STAGE_CLOSEOUT.md)。旧阶段的快照可按固定 SHA 取回。

| 想核对的事实 | 证据或操作入口 |
| --- | --- |
| 评委看到的三种超时 | [公开离线页](../../demo/rpf-133/index.html) · [固定投影原始结果](../../spikes/rpf-133/RESULT.md) · [当前新跑和配对复核](RUNBOOK.md#三分钟离线演练) |
| openJiuwen 六格实跑与独立接收 | [演练和核验命令](RUNBOOK.md#openjiuwen-复赛对照演练) · [复赛讲解稿和实测摘要](../project/STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿) · [RPF-253](https://github.com/MyKr-YSteinsK/runproof/issues/142) |
| 同场复赛视频、PPT 与技术说明 | [复跑与材料身份](../project/COMPETITION_REHEARSAL.md) · [彩排结果](../project/STAGE_CLOSEOUT.md#同场视频答辩与技术说明) · [RPF-254](https://github.com/MyKr-YSteinsK/runproof/issues/143) |
| 退款或配置的原始证据 | [本地 Reference](RUNBOOK.md#本地-reference-agent) · [调查报告](RUNBOOK.md#调查报告-v2) · [离线核验](RUNBOOK.md#核对收到的调查和原凭证) |
| Web 中交接并在停机后复核 | [RPF-209 浏览器回归](https://github.com/MyKr-YSteinsK/runproof/issues/98) · [RPF-250 单笔交接](https://github.com/MyKr-YSteinsK/runproof/issues/139) · [验证详目](../project/STAGE_CLOSEOUT.md#本轮实测与取证) |
| 产品 CI、发行检查、覆盖记录 | [运行结论](../project/CURRENT_STATE.md#验收与交付) · [覆盖范围](../../ci/runtime-product-coverage-scope.json) · [对账办法](RUNBOOK.md#归档覆盖对账) |
| 框架和真实模型有界验证 | [JiuwenSwarm 历史接缝](../../integrations/jiuwenswarm/README.md) · [RPF-129 历史开发](https://github.com/MyKr-YSteinsK/runproof/issues/14) · [RPF-132 实测](../../spikes/rpf-132/RESULT.md) |
| ConfigCenter 配置读取、回执及后续联动 | [只读演练](RUNBOOK.md#从-configcenter-读取讲解稿语言) · [RPF-252](https://github.com/MyKr-YSteinsK/runproof/issues/141) · [配置保存验收草案](UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案) · [对方 CI](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687) |
| 旧账本、版本、工程包和可恢复材料 | [维护归档](../history/MAINTENANCE_ARCHIVE.md) · [旧交接](https://github.com/MyKr-YSteinsK/runproof/blob/888456c4bebf7145bdbcdce24b20f7f56ffdd129/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md) · [清理索引](../delete/README.md) |

本机 `.local/rpf-254/materials/` 备有 MP4、PPTX、技术说明和字节摘要索引，同场接收副本在 `.local/rpf-128-129/rpf-254-receiver/`。启动与只读核验回执在 `.local/rpf-254/rehearsal/`，交付回执在 `.local/rpf-254/delivery.json`。此前冷启动原件见 `.local/rpf-253/cold-and-portable/`，只读联动的原始 GET 日志见 `.local/rpf-252/actual-read-only/`。 [竞赛归档清单](../../spikes/rpf-114/DELIVERABLES.md) · [复赛与联动准备](../project/STAGE_CLOSEOUT.md#复赛准备与只读联动)
