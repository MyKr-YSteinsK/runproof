# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前任务为 RPF-252 的竞赛讲解与只读配置联动。项目的竞赛优先级见 [D-032](DECISIONS.md#d-032竞赛优先与阶段收口)。工作区是 `D:/CS/runproof` 的 `main`，远端是 `MyKr-YSteinsK/runproof` 的 `origin/main`。交付结论绑定实际验收提交。 [阶段报告](STAGE_CLOSEOUT.md) · [Issue #141](https://github.com/MyKr-YSteinsK/runproof/issues/141)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 给评委或第一次使用的人 | 用浏览器打开 [A/B/C 离线回放](../../demo/rpf-133/index.html)。同样的超时，在当时有提交证据、已证实回滚、暂不能确认三种情况下，分别继续、结束或转人工。档案来自 RPF-132，页面展示为历史回放。 |
| 自己重新运行并交给下一位复核 | 用 `python -B -m demo.rpf133_offline rehearse .local/rpf-128-129/judge-01`。新目录同时生成 `index.html` 与 `run/`。同版本独立进程按 SQLite、事件及源码核验，Provider 0。 [命令与复核](../项目源文件/RUNBOOK.md#三分钟离线演练) |
| ConfigCenter 的演练配置 | 显式指定本机端口时，演练读一个讲解稿语言配置，另生成带版本或回退原因的 __BT__brief.md__BT__。接收端按原证据独立核验。 [用法](../项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要用于核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 工程质量和回归 | Golden Demo 提供有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python worker 与 Web 的工程链路仍有其独立证据。 [工程演示](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

上一阶段的比赛主线、历史归档和接手材料由 RPF-251 收口。 [阶段报告](STAGE_CLOSEOUT.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-252 验收绑定实现提交 `b3a739615889d55b660e350f610b1abe101a5758`。 [Issue #141](https://github.com/MyKr-YSteinsK/runproof/issues/141)

- **本机验收。** 20 项聚焦 Python 和公开文档通过。三套只监听本机的 ConfigCenter H2 样本，用同一只读接口分别取得英文版本 7、中文版本 8 或 404。每个实例仅记录一个 GET。读不到时回退中文，停止服务和去掉讲解稿后仍可独立核验。用已锁定的 openJiuwen 0.1.21 在隔离配置目录预加载后实跑固定回复，6 个会话、2 个错误配置提议被拒。无 SDK 的解释器独立复核通过。初次直接冷启动的工具调用超时仍待解决。 全部使用合成数据，Provider 0。取证位于 `.local/rpf-252/`。 [复赛与只读联动](STAGE_CLOSEOUT.md#复赛准备与只读联动)
- **产品 CI。** 473 项通过。日志绑定实际 checkout、3 项新增只读演练回归、既有浏览器交接和归档样本。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48007677273/job/147277712954)
- **Canonical Gate。** `product-runtime/v33` 1,319 项登记、987 项必需、982 项通过、5 项允许跳过、0 缺项。同一运行的日志、制品摘要、覆盖口径和源码均通过对照。 [发行前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48007677178/job/147277713143)

## 当前风险与下一阶段

复赛公示转载中有同名作品 RunProof EffectWitness，DEMO 截止写为 12 月 27 日 24:00。围绕可运行原型、三分钟内视频、答辩 PPT 与技术文档排练。当前优先复用已验证的离线场景和 openJiuwen 框架路线。配置保存联动还要明确如何独立查询原回执、目标隔离及写入授权。 [复赛与验收边界](STAGE_CLOSEOUT.md#复赛准备与只读联动) · [下一阶段清单](STAGE_CLOSEOUT.md#下一阶段任务)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
