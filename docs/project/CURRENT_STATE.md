# RunProof 当前状态

2026-12-08。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-256 新增 ConfigCenter 单笔保存的本机取证和离线核验。用真实服务包和独占合成库按原请求号确认提交、回滚或证据不足。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #145](https://github.com/MyKr-YSteinsK/runproof/issues/145)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 核对 ConfigCenter 的一次保存 | 在停写的合成 H2 库查原请求回执及对应历史。收件人可离线核对原请求与快照的指纹，把当次保存版本和此后采集的当前版本分别读出来。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-256 实现提交为 `bdef67cf5c43123ada46e42e02cbfc069b298180`。配置服务包来自 ConfigCenter `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08`，实测、退出码和最终主线对账见 `.local/rpf-256/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/bdef67cf5c43123ada46e42e02cbfc069b298180) · [ConfigCenter 对应制品](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687)

- **本机验收。** 24 项聚焦检查和旧归档核验通过，Provider 调用 0。三套独占 H2 实例分别证明回复丢失后能查证原 v2、实际回滚后仍是 v1，以及其他请求写出同样的 v2 时保留待人工。提交组只有一次原请求，另有一次独立请求推进到 v3。关停后只读采集，数据库字节和修改时间一致。错库、错原请求、读回缺失及错摘要均拒绝确认。
- **产品 CI。** 实现提交的 490 项检查通过，含 309 项 Python、164 项 Web、11 项浏览器回归、5 项 Node 和 1 项旧归档验证。从日志确认同一提交并查到新增的七个测试。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48050794965/job/147423680514)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。覆盖口径与基线一致，复核了同一次运行、同一次尝试与同一提交的日志和制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48050794923/job/147423680401)

## 当前风险与下一阶段

ConfigCenter 保存核验已覆盖 RunProof 工作区内的专用 H2 对照。下一步可在授权的隔离 MySQL 中验证同一采集方法，检查只读权限、旧库恢复后的缺失回执和另一位接手人的独立核验。正式接入需确认对方仓库和实例范围、证据采集方及其权限。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
