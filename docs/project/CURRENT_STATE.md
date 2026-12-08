# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，最新为 RPF-254 的复赛彩排、同场材料与配置回执方案。项目的竞赛优先级见 [D-032](DECISIONS.md#d-032竞赛优先与阶段收口)。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [阶段报告](STAGE_CLOSEOUT.md) · [Issue #143](https://github.com/MyKr-YSteinsK/runproof/issues/143)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 给评委或第一次使用的人 | 用浏览器打开 [A/B/C 离线回放](../../demo/rpf-133/index.html)。同样的超时，在当时有提交证据、已证实回滚、暂不能确认三种情况下，分别继续、结束或转人工。档案来自 RPF-132，页面展示为历史回放。 |
| 自己重新运行并交给下一位复核 | 用 `python -B -m demo.rpf133_offline rehearse .local/rpf-128-129/judge-01`。新目录同时生成 `index.html` 与 `run/`。同版本独立进程按 SQLite、事件及源码核验，Provider 0。 [命令与复核](../项目源文件/RUNBOOK.md#三分钟离线演练) |
| 复赛现场实跑 openJiuwen | 预装锁定 SDK 后用 `timeout_experiment rehearse` 冷启动。输出两组三格、一页离线展示与原记录。接收者用普通 Python 逐字节核对页面和报告。 [命令](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练) · [三分钟讲解稿](STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿) |
| 复赛计时彩排和答辩材料 | 本机已有 2 分 34 秒中文视频、7 页 PPT、技术说明及同一场开源 SDK 实跑的原证据。 [复现与材料索引](COMPETITION_REHEARSAL.md) |
| ConfigCenter 的演练配置 | 显式指定本机端口时，演练读一个讲解稿语言配置，另生成带版本或回退原因的 `brief.md`。接收端按原证据独立核验。 [用法](../项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要用于核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 工程质量和回归 | Golden Demo 提供有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python worker 与 Web 的工程链路仍有其独立证据。 [工程演示](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

上一阶段的比赛主线、历史归档和接手材料由 RPF-251 收口。 [阶段报告](STAGE_CLOSEOUT.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-254 材料绑定演练源码 `07c086795230574dbeebb6b22324b2426ed15240`，运行号 `8dbd9b8bccc24919b57bf0743d156fd3`。材料及报告摘要见本机 `.local/rpf-254/materials/materials.json`，资料更新提交的实际 checkout 和检查结果见 `.local/rpf-254/delivery.json`。 [技术说明](COMPETITION_REHEARSAL.md)

- **本机验收。** 锁定的 openJiuwen 0.1.21 实跑 6 个合成会话，2 次错误提议被拒，退款重试和 Provider 请求均为 0。独立进程核对页面、原始证据和摘要。复核 0.64 秒，单字节变更退出 3。PowerPoint 逐页渲染通过，视频的六段画面和旁白通过播放核对。 [计时彩排](STAGE_CLOSEOUT.md#同场视频答辩与技术说明)
- **产品 CI。** 演练源码的 477 项已通过，其中 296 项 Python，并含网页、浏览器和归档回归。 [演练源码的产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48017928103/job/147311461863)
- **Canonical Gate。** 演练源码使用 `product-runtime/v33`，登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。绑定同一次运行的日志与制品核对通过。 [演练源码的发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48017928008/job/147311467004)

## 当前风险与下一阶段

复赛公示转载列有 RunProof EffectWitness，DEMO 截止写为 12 月 27 日 24:00。下一步是人工走一次答辩，用同场材料核对赛事后台的实际上传条件。ConfigCenter 已有本机只读联动。配置保存回执草案已明确请求号、版本前提、可信读回、失败裁决和数据范围，跨仓执行待决定。 [下一阶段清单](STAGE_CLOSEOUT.md#下一阶段任务) · [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
