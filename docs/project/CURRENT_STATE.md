# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前工作为竞赛阶段收口 RPF-251。项目的竞赛优先级见 [D-032](DECISIONS.md#d-032竞赛优先与阶段收口)。工作区是 `D:/CS/runproof` 的 `main`，远端是 `MyKr-YSteinsK/runproof` 的 `origin/main`。交付结论绑定实际验收提交。 [阶段报告](STAGE_CLOSEOUT.md) · [Issue #140](https://github.com/MyKr-YSteinsK/runproof/issues/140)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 给评委或第一次使用的人 | 用浏览器打开 [A/B/C 离线回放](../../demo/rpf-133/index.html)。同样的超时，在当时有提交证据、已证实回滚、暂不能确认三种情况下，分别继续、结束或转人工。档案来自 RPF-132，页面展示为历史回放。 |
| 自己重新运行并交给下一位复核 | 用 `python -B -m demo.rpf133_offline rehearse .local/rpf-128-129/judge-01`。新目录同时生成 `index.html` 与 `run/`。同版本独立进程按 SQLite、事件及源码核验，Provider 0。 [命令与复核](../项目源文件/RUNBOOK.md#三分钟离线演练) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要用于核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 工程质量和回归 | Golden Demo 提供有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python worker 与 Web 的工程链路仍有其独立证据。 [工程演示](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

本轮上一份交付是 RPF-250。单笔核验的可选 `--handoff` 能把文件身份、操作或收据编号及接手命令一起保留。其余逐次交付、异常处理和版本兼容细节从截止提交和证据索引查阅。 [RPF-250](https://github.com/MyKr-YSteinsK/runproof/issues/139) · [证据与归档](../history/MAINTENANCE_ARCHIVE.md) · [此前完整状态](https://github.com/MyKr-YSteinsK/runproof/blob/888456c4bebf7145bdbcdce24b20f7f56ffdd129/docs/project/CURRENT_STATE.md)

## 验收与交付

- **本机验收。** 新演练、重复只读复核、跨目录接收、错配材料拒绝及旧 Reference 复核见 [阶段报告](STAGE_CLOSEOUT.md)。真实业务和 Provider 使用量为 0。
- **产品 CI。** 开工基线 `888456c4bebf7145bdbcdce24b20f7f56ffdd129` 有 468 项通过，核对的运行见 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47992915575)。
- **Canonical Gate。** 开工基线 `product-runtime/v33` 有 1,319 项登记、987 项必需、982 项通过、5 项规则允许跳过、0 缺项。历史的 534／516 缺项已退出当前状态。每次交付检查同次运行、尝试和 checkout，专项规则按 [D-031](DECISIONS.md#d-031按当前支持的产品能力确定发行检查) 执行。 [开工门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47992915665)

## 当前风险与下一阶段

ConfigCenter 已有同事务写入回执、版本前提和只读恢复工具。经过独立复核的两仓证据可以用于制定接口目标。实际联动验收、第三方写入接入、真实业务、竞赛投递和发布还需要各自的验收与授权。先确定目标赛道和可实际验收的 ConfigCenter 单动作试验，再以相同场景验证框架适配。 [取舍及顺序](../项目源文件/UPGRADE_REVIEW.md) · [下一阶段清单](STAGE_CLOSEOUT.md#下一阶段任务)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
