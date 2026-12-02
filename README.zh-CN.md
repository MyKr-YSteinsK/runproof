# RunProof

[English](README.md) | [简体中文](README.zh-CN.md)

RunProof 是一个面向有状态工具调用的 **Agent Reliability & Release Engineering Platform**。它帮助工程师查清 Agent 动作产生了什么变化，通过独立证据核验业务状态，并把失败变成可复跑的测试。

## 离线查看三种超时结果

从检出目录用浏览器打开[单文件演示](demo/rpf-133/index.html)，也可以下载 HTML 后在本地打开。切换 A、B、C，查看退款超时后决策时能读到什么、由谁裁决，以及结束后查到了哪些收据。DeepSeek 历史回放记录了四次 Provider 请求。本地打开和切换页面均为零请求。

在仓库根使用已安装且带 SQLite 的 CPython 3.11+。先复核固定的公开投影，再选择尚不存在的路径，新跑一次确定性 Reference，并独立复核在相同界面导出的结果。复核下载副本时，在 `verify` 后传入该 HTML 路径。

```sh
python -B -m demo.rpf133_offline verify
python -B -m runtime.runproof_runtime.effectwitness.timeout_experiment run .local/rpf-128-129/reference-133 --engine reference
python -B -m demo.rpf133_offline export-reference .local/rpf-128-129/reference-133 .local/rpf-133/reference.html
python -B -m demo.rpf133_offline verify .local/rpf-133/reference.html --reference .local/rpf-128-129/reference-133
```

打开 `.local/rpf-133/reference.html` 查看新跑结果。两种模式都使用合成业务。公开回放复核覆盖固定投影。Reference 复核读取本次原始 SQLite 和事件记录。[实测与证据](spikes/rpf-133/RESULT.md)

## 运行本地 Reference Agent

Windows 需要 PowerShell 7.2+、Node 22+、带 SQLite 的 CPython 3.11+。首次检出后运行一次 `npm ci`。将 `$py` 和 `$node` 分别设为已安装的 python.exe 和 node.exe 的绝对路径。日常在仓库根目录运行一条命令。

```powershell
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node
```

打开启动器给出的地址，保留 nonce。勾选确认并运行一次。在**行动时间线**查看 `refund_order` 意图、`UNKNOWN_OUTCOME` 和订单的 Authority 独立读回。选择退款意图，在**查看所选事件的绑定**中找到 `action_id`，再到**订单退款 → 故障四态与收据详情**核对唯一一条收据的 `operation_id`。这条收据确认退款在工具响应被抑制前已提交。再核对已验证反馈的摘要与 `apply_config` 的输入反馈 SHA-256。配置变更是 Controller 单独批准的业务动作。两步都只操作虚构业务状态，Provider 调用为零。

调查证据暂不可用时，已确认的会话、时间线和执行时记录的读回收据仍可查看。点击**刷新只读结果**可重新读取调查报告。记录为 `COMPLETED` 的会话仍可单独下载 Witness。若运行中断，等调查报告可用后再下载。

将 `$file` 设为下载所得 JSON 的绝对路径，在同一检出中复核内容。

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file $file
```

`INVALID_INPUT / ARTIFACT_UNREADABLE` 表示验证器没能读到文件。核对路径和读取权限后可重新复核。若返回 `REJECTED`，说明文件已读到，按返回的原因调查。

`CONTENT_CHECKED_LOCAL` 表示内容复核通过，外部签发者为 `NOT_ESTABLISHED`。只有从独立可信渠道获得摘要后，才将其赋给 `$anchor` 并添加 `--expected-sha256 $anchor`。调查报告 v2 中，触发或观察为未知表示缺少持久化故障证据。SQLite 收据可单独核验。旧文件请使用匹配源码版本随附的验证命令。

将 `$nonce` 设为启动器输出的 nonce。停机后用同一 nonce 只读重开。

```powershell
.\demo\competition-bundle\stop.ps1 -Nonce $nonce
.\demo\competition-bundle\start.ps1 -PythonExe $py -NodeExe $node -Reopen $nonce
```

打开启动器给出的地址，核对同一会话及原收据。可追加 `?session=<id>&event=<seq>` 直达已记录的事件。调查结束后使用相同的停止命令。[工程包说明](demo/competition-bundle/README-COMPLETE.zh-CN.md)

### 比较本地决策策略

在仓库根运行六组场景，或指定一组。每组为两种策略分别创建新的 SQLite owner。每次运行使用新的输出目录。

```powershell
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation run .local/rpf-117/comparison
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation verify .local/rpf-117/comparison
& $py -B -m runtime.runproof_runtime.effectwitness.policy_evaluation run .local/rpf-117/altered --case ALTERED_VALUE_KEEP_DIGEST
```

反馈内容被改动时，参考策略停手，顺序型对照仍提出配置变更，随后由 Controller 拒绝。默认对照使用确定性策略，Provider 调用为零。[运行手册](docs/项目源文件/RUNBOOK.md) · [实测对照](spikes/rpf-117/RESULT.md)

对单个场景执行 `run → verify → explain`，在浏览器打开 HTML。两列分别展示反馈、意图、Controller 裁决和独立收据。按原诊断路径和事件序号可回查两种策略各自的证据。[单场景命令](docs/项目源文件/RUNBOOK.md#单场景对照报告) · [证据示例](spikes/rpf-121/RESULT.md)

用 `--fixture-model` 对照参考策略和预编写的 Chat Completions 回复。复核只读保存的回复和 SQLite 记录，全程无需发送请求或执行工具。报告给出两步决策、业务收据和宿主安全结果。实测覆盖合成回复，Provider 调用为零。[运行命令与实测](spikes/rpf-118/RESULT.md)

RPF-119 用 11 次真实 DeepSeek 请求完成六组虚构业务场景的评测。正常场景完成退款和配置变更，其余五组均在配置变更前停手。离线复核通过，依据是保存的回复、预算账本和 SQLite 收据。[RPF-119 实测](spikes/rpf-119/RESULT.md)

## 它是什么

RunProof 将 Candidate Agent Version 连接到有状态评测、可观察轨迹与环境状态、确定性证据、失败调查、回归历史、统计可靠性以及只读的 Quality Gate 决策。

它不只是普通的通用评测运行器：

- 它包含两个显式的参考 Agent：`Production Change` 与 `Incident Remediation`。
- 它把 Agent 行为与平台/环境故障分开建模。
- 它将 `UNKNOWN_OUTCOME` 和 `RECONCILE_REQUIRED` 作为一等安全状态。
- 它保留原始证据与 canonical identity，同时让派生调查和统计结论可追溯。
- 它绝不把 `ELIGIBLE` 当成 deploy 或 release 授权。

## 为什么存在

Agent 可能返回看似合理的答案，却把环境留在错误状态、误判外部依赖，或在副作用已经发生后丢失响应。RunProof 让这些情况可以复现、审查和复用：人可以沿着 Candidate → Failure → Regression → Gate → 最终决策边界追踪证据。

## 核心闭环

```text
Candidate Agent Version
        ↓
Stateful Evaluation
        ↓
Run / Trajectory / State Diff
        ↓
Failure Investigation
        ↓
Failure → Regression
        ↓
Failure Intelligence
        ↓
Statistical Reliability
        ↓
Quality Policy
        ↓
Release Decision（只读决策）
```

`ELIGIBLE` 只表示在当前证据范围内，策略评估没有发现阻断条件。它不会发布产品、部署服务，也不会向 Agent、worker 或 runtime 授予权限。

## Golden Demo

本地 Golden Demo 展示从有状态 Run、调查到发布判定的平台链路。它使用 reviewed evidence、正式 Control Plane、PostgreSQL canonical metadata、不可变本地 artifact store 和 durable worker。可在本地运行，无需 Provider 或云账号。

```powershell
powershell -ExecutionPolicy Bypass -File demo/start-demo.ps1
```

打开 <http://127.0.0.1:4173/overview>。五到十分钟的完整路径见 [docs/DEMO.zh-CN.md](docs/DEMO.zh-CN.md) 和 [docs/DEMO.md](docs/DEMO.md)。

## EffectWitness 演示

RPF-114 离线参考 Agent 在本地演示了先退款、后变更配置。Controller 逐次判断动作能否执行。响应丢失后，独立只读 Authority 查询业务状态，下载的 Witness 与独立账本读回一致。该运行使用确定性 Agent，Provider 请求为零。[验收结果](spikes/rpf-114/RESULT.md) · [工程包入口](demo/competition-bundle/README-COMPLETE.zh-CN.md)

可选的 Windows 本地配置通过 `/effectwitness/live-local` 创建虚构 SQLite 会话。确定性策略根据独立核验的订单反馈选择配置实验，Provider 预约为零。[本地产品指南](docs/EFFECTWITNESS_LOCAL_PRODUCT.zh-CN.md)

`main` 的 `/effectwitness/workbench` 提供历史记录工作台。静态包仅需 Node.js，分别展示订单退款研究与独立的历史运维 Witness。记录模式无需 Provider 凭据或业务后端。构建、打包与离线证据复核见[交付指南](docs/EFFECTWITNESS_DELIVERY.zh-CN.md)。

## 有证据支持的边界

### 当前范围内已证明

- 面向只读调查的 Desktop Web Control Plane。
- Java/Spring Control Plane、PostgreSQL canonical metadata 与 HTTP/JSON 边界。
- 不可变、经验证的 artifact 引用和 append-only decision history。
- Python Agent/Evaluation Runtime 与 PostgreSQL poll/claim durable worker。
- 有状态 Controlled Simulation、失败复现、Regression 晋升、Failure Intelligence 与统计 trial 语义。
- 能记录 canonical evidence 并回读决策的 hosted GitHub Actions Release Gate。
- 带有显式子进程 ownership 和 fail-closed 清理检查的 Windows 本地 Golden Demo 生命周期。

已核实的接管基线 Canonical Release Gate 在必需覆盖率检查失败。[当前状态](docs/project/CURRENT_STATE.md)

### 未声明或未授权

仓库不声明 Production HA、托管云部署、S3 durability、human Approval service、OAuth/OIDC/SSO、多租户 RBAC、broker/scheduler/autoscaling、真实破坏性 Production remediation 或长期 live Provider probability。当前任何 Agent、worker 或 `ELIGIBLE` Decision 都不能执行 release 或 deploy。

## 公共文档

| 用途 | English | 简体中文 |
|---|---|---|
| 架构与边界 | [ARCHITECTURE.md](docs/ARCHITECTURE.md) | [ARCHITECTURE.zh-CN.md](docs/ARCHITECTURE.zh-CN.md) |
| Reliability 语义 | [RELIABILITY_MODEL.md](docs/RELIABILITY_MODEL.md) | [RELIABILITY_MODEL.zh-CN.md](docs/RELIABILITY_MODEL.zh-CN.md) |
| 本地 Golden Demo | [DEMO.md](docs/DEMO.md) | [DEMO.zh-CN.md](docs/DEMO.zh-CN.md) |
| 技术术语表 | [GLOSSARY.md](docs/GLOSSARY.md) | [GLOSSARY.zh-CN.md](docs/GLOSSARY.zh-CN.md) |
| 验证历史 | [VERIFICATION_HISTORY.md](docs/history/VERIFICATION_HISTORY.md) | [VERIFICATION_HISTORY.zh-CN.md](docs/history/VERIFICATION_HISTORY.zh-CN.md) |
| 能力历史 | [CAPABILITY_HISTORY.md](docs/history/CAPABILITY_HISTORY.md) | [CAPABILITY_HISTORY.zh-CN.md](docs/history/CAPABILITY_HISTORY.zh-CN.md) |

canonical governance 文件不复制为翻译副本：[AGENTS.md](AGENTS.md)、[PROJECT_BRIEF.md](docs/project/PROJECT_BRIEF.md)、[DECISIONS.md](docs/project/DECISIONS.md) 和 [CURRENT_STATE.md](docs/project/CURRENT_STATE.md)。`CURRENT_STATE.md` 只保存当前快照；历史验证放在 `docs/history/`。

## 验证入口

轻量公共文档合同使用下面的命令校验：

```powershell
python ci/verify-public-docs.py
```

仓库主要检查仍然是：

```powershell
npm test
npm run typecheck
npm run build
python -m unittest discover -s runtime/tests -p 'test_*.py' -v
python runtime/verify-reviewed-artifacts.py
mvn -q test package -f control-plane/pom.xml
python demo/verify-golden-demo.py --root . --json
python ci/run_release_gate.py
```

最后一个命令在 Docker/Java/Python 前置条件可用时创建一次 fresh local canonical gate；它不授权也不执行 release。

## 仓库地图

- [control-plane/README.md](control-plane/README.md)：正式 Java/Spring Control Plane 与 API 边界。
- [runtime/README.md](runtime/README.md)：Python runtime、evidence、evaluation 和 worker 入口。
- [web/README.md](web/README.md)：Web read model 与 presentation 实现。
- [demo/](demo/)：Golden Demo profile、seed、生命周期和 verifier。
- [spikes/](spikes/) 保存历史证据和部分可运行的契约探针。[归档索引](docs/history/MAINTENANCE_ARCHIVE.md)
- [docs/project/](docs/project/)：canonical product brief、decisions 和 current state。
- [项目接管入口](docs/项目源文件/00-START_HERE.md) 提供维护者和 GPT Project 的上下文、运行手册与待确认方案。

当前生命周期为 `Stabilization`。产品版本、部署与 release 状态只由 canonical project state 和已验证的交付证据报告。
