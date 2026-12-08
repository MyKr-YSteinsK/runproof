# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前任务为 RPF-253 的 openJiuwen 冷启动和证据交接。项目的竞赛优先级见 [D-032](DECISIONS.md#d-032竞赛优先与阶段收口)。工作区是 `D:/CS/runproof` 的 `main`，远端是 `MyKr-YSteinsK/runproof` 的 `origin/main`。交付结论绑定实际验收提交。 [阶段报告](STAGE_CLOSEOUT.md) · [Issue #142](https://github.com/MyKr-YSteinsK/runproof/issues/142)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 给评委或第一次使用的人 | 用浏览器打开 [A/B/C 离线回放](../../demo/rpf-133/index.html)。同样的超时，在当时有提交证据、已证实回滚、暂不能确认三种情况下，分别继续、结束或转人工。档案来自 RPF-132，页面展示为历史回放。 |
| 自己重新运行并交给下一位复核 | 用 `python -B -m demo.rpf133_offline rehearse .local/rpf-128-129/judge-01`。新目录同时生成 `index.html` 与 `run/`。同版本独立进程按 SQLite、事件及源码核验，Provider 0。 [命令与复核](../项目源文件/RUNBOOK.md#三分钟离线演练) |
| 复赛现场实跑 openJiuwen | 预装锁定 SDK 后用 `timeout_experiment rehearse` 冷启动。输出两组三格、一页离线展示与原记录。接收者用普通 Python 逐字节核对页面和报告。 [命令](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练) · [三分钟讲解稿](STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿) |
| ConfigCenter 的演练配置 | 显式指定本机端口时，演练读一个讲解稿语言配置，另生成带版本或回退原因的 `brief.md`。接收端按原证据独立核验。 [用法](../项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要用于核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 工程质量和回归 | Golden Demo 提供有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python worker 与 Web 的工程链路仍有其独立证据。 [工程演示](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

上一阶段的比赛主线、历史归档和接手材料由 RPF-251 收口。 [阶段报告](STAGE_CLOSEOUT.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-253 验收绑定实现提交 `d4df28d1639115d035f3614c0737ff6a26928650`。 [Issue #142](https://github.com/MyKr-YSteinsK/runproof/issues/142)

- **本机验收。** Windows 上两个新进程从精简环境启动锁定的 openJiuwen 0.1.21，每次 6 个合成会话、2 个错误配置提议被拒、0 次退款重试、Provider 0。接收副本用无 SDK 的 Python 核对原记录与 HTML，错配及一字节改动均被拒，Edge 能打开六格。RPF-252 两份原始记录兼容通过。65 项聚焦 Python 和公开文档检查通过。命令及摘要在 `.local/rpf-253/`。 [实测记录](STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿)
- **产品 CI。** 477 项通过，其中 296 项 Python。实际 checkout、4 项本轮新增回归、网页、浏览器与归档用例均从日志核对。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48016136452/job/147305528330)
- **Canonical Gate。** `product-runtime/v33` 1,319 项登记、987 项必需、982 项通过、5 项允许跳过、0 缺项。同一运行的 checkout、制品及覆盖对账通过。状态文档推送的复核另有本机 `.local/rpf-253/delivery.json`。 [发行前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48016136720/job/147305528612)

## 当前风险与下一阶段

复赛公示转载列有 RunProof EffectWitness，DEMO 截止写为 12 月 27 日 24:00。下步以同一次六格运行做计时彩排、三分钟以内视频、答辩 PPT 和技术说明，记录同一提交与报告摘要。ConfigCenter 已有本机只读联动。配置保存先明确请求号、读回接口、目标隔离和写入授权。 [复赛与验收边界](STAGE_CLOSEOUT.md#复赛准备与只读联动) · [下一阶段清单](STAGE_CLOSEOUT.md#下一阶段任务)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
