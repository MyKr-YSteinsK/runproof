# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-255 让命令行、任务执行器和回归共享已审查的 Agent 登记。它们按相同的配置选择执行入口、场景和核验规则，错配在业务执行前拒绝。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #144](https://github.com/MyKr-YSteinsK/runproof/issues/144)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-255 实现提交为 `991200bdf42582edb0265caaeb6813647b8c8404`。本机命令、日志、旧证据的正反对照和最终主线对账见 `.local/rpf-255/delivery.json`。 [GitHub 提交](https://github.com/MyKr-YSteinsK/runproof/commit/991200bdf42582edb0265caaeb6813647b8c8404)

- **本机验收。** 53 项运行与回归、110 项请求与证据兼容检查通过。两种 Agent 各覆盖正常、旧失败和回复丢失。生产变更使用内存环境，故障处置使用进程内模拟，任务派发使用控制服务替身。第三种 Agent 为测试登记。Provider 调用 0。保全的旧调查和原 Witness 字节一致，用匹配源码通过独立核验。错源码与错摘要均退出 3。
- **产品 CI。** 实现提交的 483 项通过，含 302 项 Python、164 项 Web、11 项浏览器回归、5 项 Node 和 1 项旧归档验证。从日志确认同一提交并查到新增的六个测试。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48038081184/job/147379910851)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同一次尝试与同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48038081078/job/147379910866)

## 当前风险与下一阶段

下一批候选是核验 ConfigCenter 的单笔配置保存。用合成配置验证提交后丢回复、确定回滚和读回不足三种情况。按原请求号、版本和可信回执独立判断，避免因超时重复写入。现有联动只用于读取演练配置。跨仓的执行目标与权限由所有者确认后再进入实施。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
