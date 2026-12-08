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

RPF-251 验收绑定实现提交 `4ed4581a1a87e03d264b71f242491a774a75ff3f`。源码、双语入口、证据与项目源随唯一 `main` 交付。状态回填在随后提交，由其托管检查单独核验。 [GitHub Issue](https://github.com/MyKr-YSteinsK/runproof/issues/140)

- **本机验收。** 41 项聚焦 Python、164 项 Web、11 项交接浏览器回归、类型检查、构建和公开文档通过。Edge 离线点击公开回放和新演练各三格，换目录核验通过，错配与改动指纹被拒绝。另用真实本机启动脚本创建一次合成会话，原目录以只读模式重开并下载调查与 Witness，停机后独立通过核验。重开新增业务 POST 为 0，本轮 Provider 0。原始证据见 `.local/rpf-251/`。 [复现与回执索引](STAGE_CLOSEOUT.md#本轮实测与取证)
- **产品 CI。** 本次 470 项通过，含 289 项 Python、164 项 Web、11 项浏览器、5 项 Node 和 1 项归档回归。已从日志核对源码及新演练的两项用例。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48000294485/job/147253489553)
- **Canonical Gate。** `product-runtime/v33` 从 1,319 项登记中要求 987 项，982 项通过、5 项规则允许跳过、0 缺项。三份制品对同一运行、尝试、提交及 RPF-89 逐项结果通过对照。 [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48000294484/job/147253490104)

## 当前风险与下一阶段

ConfigCenter 已有同事务写入回执、版本前提和只读恢复工具。经过独立复核的两仓证据可以用于制定接口目标。实际联动验收、第三方写入接入、真实业务、竞赛投递和发布还需要各自的验收与授权。先确定目标赛道和可实际验收的 ConfigCenter 单动作试验，再以相同场景验证框架适配。 [取舍及顺序](../项目源文件/UPGRADE_REVIEW.md) · [下一阶段清单](STAGE_CLOSEOUT.md#下一阶段任务)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
